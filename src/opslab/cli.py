import argparse
import asyncio
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import httpx

from opslab import (
    baseline,
    clock,
    economics,
    factory,
    historian,
    integration,
    measure,
    opcua,
    rates,
    session,
    snapshot,
    trace,
    up,
)
from opslab.advance import FOLDER, advance
from opslab.erp.actions import Books
from opslab.erp.book import Booker
from opslab.erp.client import Client, ErpError
from opslab.erp.load import Loader
from opslab.mail import Post
from opslab.mes import sync
from opslab.mes.client import Mes, MesError
from opslab.profile import DEFAULT_PATH, Enterprise, load
from opslab.sim.run import compare, read_log, report, simulate
from opslab.sim.scenario import load_scenario
from opslab.validation import report as report_of_validation


def summary(path: Path) -> str:
    enterprise = load(path)
    units = economics.demand(enterprise)
    statement = economics.income_statement(enterprise)
    revenue = statement["revenue"]
    headcount = sum(d.headcount for d in enterprise.departments)

    out = [f"{enterprise.company.name}: {headcount} employees", "", "Annual plan (EUR million)"]
    out += [f"  {name.replace('_', ' '):18}{value / 1e6:7.2f}" for name, value in statement.items()]
    out += ["", "Revenue by segment"]
    out += [f"  {s:6}{v / revenue:6.0%}" for s, v in economics.revenue_by_segment(enterprise).items()]
    out += ["", "Product       units/year   revenue M   material share   line"]
    for p in enterprise.products:
        share = economics.material_cost(enterprise, p) / p.price
        out.append(f"  {p.id:10}{units[p.id]:>12,}{units[p.id] * p.price / 1e6:12.2f}{share:17.0%}   {p.line}")
    out += ["", "Line utilization at average demand"]
    utilization = economics.line_utilization(enterprise)
    out += [f"  {line.id}  {utilization[line.id]:4.0%}  {line.name}" for line in enterprise.lines]
    return "\n".join(out)


def finance(enterprise: Enterprise, scenario: str, seed: int, until: date) -> str:
    """Budget against actual by month, the latest cash forecast and what each product costs to make."""
    events = simulate(enterprise, until, seed, load_scenario(scenario), runs=None).events
    out = ["Results against budget, EUR k", f"{'':10}{'revenue':>18}{'result':>18}{'cash':>9}",
           f"{'month':10}{'budget':>9}{'actual':>9}{'budget':>9}{'actual':>9}{'':>9}"]  # fmt: skip
    for event in events:
        if event.activity != "month closed":
            continue
        data = event.data
        sides = [data["budget"], data["actual"]]
        results = [s["revenue"] - sum(v for k, v in s.items() if k != "revenue") for s in sides]
        figures = [s["revenue"] for s in sides] + results + [data["cash"]]
        out.append(f"{data['year']}-{data['month']:02d}   " + "".join(f"{v / 1e3:9,.0f}" for v in figures))
    forecasts = [e for e in events if e.activity == "cash forecast"]
    if forecasts:
        latest = forecasts[-1]
        out += ["", f"Cash forecast of {latest.time:%Y-%m-%d}, EUR k, before taxes on sales and profit"]
        out += [f"  week of {monday}  {balance / 1e3:9,.0f}" for monday, balance in latest.data["weeks"]]
    out += ["", "Cost per unit at planned volume, EUR"]
    out.append(f"{'product':10}{'price':>8}{'materials':>11}{'labour':>8}{'overhead':>10}{'margin':>8}")
    for product, c in economics.unit_costs(enterprise).items():
        margin = c["price"] - c["materials"] - c["labour"] - c["overhead"]
        out.append(f"{product:10}{c['price']:8.2f}{c['materials']:11.2f}{c['labour']:8.2f}"
                   f"{c['overhead']:10.2f}{margin:8.2f}")  # fmt: skip
    return "\n".join(out)


def last_day(until: date | None) -> date:
    """Ending today keeps ERPNext, which judges "overdue" by the real date, in step with the simulation."""
    latest = rates.last_covered(rates.load())
    if until is None:
        until = min(date.today(), latest)
        if until < date.today():
            print(f"note: exchange rates end on {latest}; simulating until {until} (see fetch-rates)")
    if not date(2026, 1, 1) <= until <= latest:
        sys.exit(f"error: --until must be from 2026-01-01 to {latest}, the last day with an exchange rate")
    return until


def moment(until: date) -> datetime | None:
    """A run up to today ends now: what comes later today has not happened."""
    return datetime.now() if until == date.today() else None


def run_simulation(args) -> None:
    enterprise, until = load(), last_day(args.until)
    scenario = load_scenario(args.scenario)
    books = None
    if not args.no_erp:
        clock.real()
        books = Books(Client(), enterprise)
        if books.has_postings():
            raise RuntimeError("ERPNext already has postings: run infra/erpnext/reset.sh and load-erp first")
    print(f"scenario {scenario.name}, seed {args.seed}, 2026-01-01 to {until}")
    book = None
    if books:
        post = Post(enterprise)
        post.empty()  # a new history: mail of an earlier one would contradict it
        book = Booker(books, post)
    run = simulate(enterprise, until, args.seed, scenario, book=book, stop=moment(until))
    print("\n" + report(run, until))
    if books:
        names = {a.number: a.name for a in enterprise.accounts}
        print("\nERPNext balances, PLN (debit positive)")
        for number, balance in books.balances().items():
            print(f"  {number}  {names[number]:45}{balance:16,.2f}")
    print(f"\nEvent log: {run.log}")


def catch_up(to: datetime | None = None) -> None:
    new, until, _ = advance(to=to)
    print(f"booked {sum(new.values())} new events up to {until}")
    for activity, count in sorted(new.items()):
        print(f"  {count:5}  {activity}")


def follow(order: str | None) -> None:
    events = read_log(FOLDER / "events.jsonl")
    order = order or trace.pick(events, load())
    steps = trace.chain(events, order)
    print(f"{order}\n")
    print("\n".join(trace.lines(steps)))
    try:
        mes = Mes()
    except (MesError, OSError, httpx.HTTPError):
        mes = None
    if mes:
        print("\nOpenMES:\n  " + "\n  ".join(trace.mes_notes(steps, mes) or ["no work order on a line it follows"]))
    problems = trace.order_problems(steps) + trace.verify(steps, Client(), mes)
    print(f"\nchecked against ERPNext{' and OpenMES' if mes else ' (OpenMES is not running)'}:", end=" ")
    print("\n  " + "\n  ".join(problems) if problems else "all agree")


def mes_sync(line_id: str) -> None:
    enterprise, mes = load(), Mes()
    line = next((line for line in enterprise.lines if line.id == line_id), None)
    if line is None:
        raise ValueError(f"no line {line_id!r} in production.yaml")
    sync.load_line(mes, enterprise, line)
    orders, result = sync.send_orders(Client(), mes, enterprise, line)
    print(f"{line.id}: {len(line.stations)} stations and its products are in OpenMES")
    for order in orders:
        print(f"  {order['order_no']}  {order['product_type_code']:6}{order['planned_qty']:8.0f} units")
    if not orders:
        print("no open work orders")
        return
    counts = result["data"]
    print(f"{counts['imported']} orders new in OpenMES, {counts['skipped']} already there")


def company_up(args) -> None:
    """Everything running and up to date: a new company is simulated, an existing one is carried on to today."""
    if args.reset and not args.yes:
        print(
            "This deletes everything in ERPNext, OpenMES, the historian and SCADA, including what you entered by hand."
        )
        if input("Type reset to go on: ").strip() != "reset":
            sys.exit("nothing was changed")
    up.systems(args.reset)
    enterprise = load()
    client = Client()
    if Books(client, enterprise).has_postings():
        if not (FOLDER / "events.jsonl").exists():
            raise RuntimeError("ERPNext holds a history this folder has no log of: run `opslab up --reset`")
        print("bringing the company up to today")
        catch_up()
    else:
        print("loading the company into ERPNext")
        Loader(client, enterprise).run()
        run_simulation(argparse.Namespace(until=None, scenario=args.scenario, seed=args.seed, no_erp=False))
    mes_sync("L2")
    print("\nThe company is running.")
    print("  ERPNext    http://localhost:8080   Administrator, password in infra/erpnext/.env")
    print("  OpenMES    http://localhost:8081   admin, password in infra/openmes/.env")
    print("  historian  http://localhost:3000   admin, password in infra/historian/.env")
    print("  SCADA      http://localhost:1881   no login")
    print(f"  mail       IMAP localhost:1143     {enterprise.company.purchasing_email}, password in infra/mail/.env")
    print("Next: `uv run opslab line L2 --live` makes units on the 3D line (needs Open Industry Project).")


def main() -> None:
    parser = argparse.ArgumentParser(prog="opslab")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("summary", help="check the enterprise definition and print what it implies")
    command.add_argument("--path", type=Path, default=DEFAULT_PATH)
    command = commands.add_parser("up", help="start every system and bring the company up to today")
    command.add_argument("--reset", action="store_true", help="delete all data first and simulate again")
    command.add_argument("--yes", action="store_true", help="with --reset: do not ask")
    command.add_argument("--scenario", default="baseline", help="for a new company: a file in scenarios/")
    command.add_argument("--seed", type=int, default=1, help="for a new company: the same seed gives the same run")
    commands.add_parser("load-erp", help="load the enterprise definition into the running ERPNext")
    command = commands.add_parser("simulate", help="run the company from 1 January 2026 and book it in ERPNext")
    command.add_argument("--until", type=date.fromisoformat, help="last simulated day (default: today)")
    command.add_argument("--scenario", default="baseline", help="a file in scenarios/")
    command.add_argument("--seed", type=int, default=1, help="the same seed gives the same run")
    command.add_argument("--no-erp", action="store_true", help="only simulate, without ERPNext (seconds)")
    command = commands.add_parser("advance", help="book in ERPNext what has happened since the last run, up to today")
    command.add_argument("--to", type=datetime.fromisoformat, help='a simulated moment, e.g. "2026-09-02 08:00"')
    command = commands.add_parser("cutover", help="hand a process to a solution from outside (docs/integration.md)")
    command.add_argument("process", help="purchasing, planning.release or planning.sequence")
    command = commands.add_parser("live", help="let the company live on, a few hours at a time, beside such a solution")
    command.add_argument("--to", type=datetime.fromisoformat, required=True, help='e.g. "2026-09-30 17:00"')
    command.add_argument("--step", type=float, default=4, help="hours of the office day between stops")
    command.add_argument("--run", default="", help="a command to call at every stop, like a scheduled job")
    command.add_argument("--pause", type=float, default=0, help="seconds to wait at every stop")
    command = commands.add_parser("trace", help="follow a sales order from quotation to payment and check the systems")
    command.add_argument("order", nargs="?", help="a sales order such as SO-00474; default: the latest OEM order")
    command = commands.add_parser("snapshot", help="keep the company as it stands, or go back to it")
    command.add_argument("action", choices=["save", "restore"])
    command.add_argument("name")
    command = commands.add_parser("validate", help="test whether known phenomena appear (docs/validation.md)")
    command.add_argument("tests", nargs="*", help="K1 K2 T1 ... T6; all, written to docs/, when none are named")
    command = commands.add_parser("compare", help="run scenarios side by side, without ERPNext")
    command.add_argument("scenarios", nargs="+")
    command.add_argument("--seeds", type=int, default=5, help="runs to average per scenario")
    command.add_argument("--since", type=date.fromisoformat, default=date(2026, 3, 1), help="skip the start-up weeks")
    command.add_argument("--until", type=date.fromisoformat, help="last simulated day (default: today)")
    command = commands.add_parser("baseline", help="write docs/baseline.md from many runs, without ERPNext")
    command.add_argument("--runs", type=int, default=20)
    command = commands.add_parser(
        "finance", help="budget against actual, cash forecast and unit costs, without ERPNext"
    )
    command.add_argument("--scenario", default="baseline", help="a file in scenarios/")
    command.add_argument("--seed", type=int, default=1, help="the same seed gives the same run")
    command.add_argument("--until", type=date.fromisoformat, help="last simulated day (default: today)")
    command = commands.add_parser("inspect", help="score a method of visual inspection on a dataset")
    command.add_argument("method", choices=["anomaly", "vlm"])
    command.add_argument("--data", type=Path, default=Path("data/vision/autovi"))
    command.add_argument("--model", default="qwen3-vl-8b", help="with vlm: the name the server knows it by")
    command.add_argument("--url", default="http://127.0.0.1:8090/v1", help="with vlm: an OpenAI-compatible server")
    command.add_argument("--reference", action="store_true", help="with vlm: show a good part beside the image")
    command.add_argument("--crop", action="store_true", help="first cut each image to the inspected area (crops.yaml)")
    command.add_argument("--label", help="name of the result file (default: from the above)")
    command = commands.add_parser("mes-sync", help="hand a line, its products and open work orders to OpenMES")
    command.add_argument("line", nargs="?", default="L2")
    command = commands.add_parser("build-line", help="write the 3D scene of a line for Open Industry Project")
    command.add_argument("line", help="a line id from production.yaml, e.g. L2")
    command = commands.add_parser("line", help="open a line in 3D and show its signals, until the window is closed")
    command.add_argument("line", nargs="?", default="L2")
    command.add_argument("--live", action="store_true", help="count what it makes in OpenMES and ERPNext")
    command.add_argument("--every", type=float, default=2, help="with --live: minutes between reports")
    command = commands.add_parser("measure", help="run a 3D line without graphics and count output and losses")
    command.add_argument("line", nargs="?", default="L2")
    command.add_argument("--hours", type=float, default=24, help="simulated hours (24 take some minutes)")
    command.add_argument("--seed", type=int, default=1, help="the same seed gives the same run")
    command.add_argument("--save", action="store_true", help="use the result in the yearly simulation")
    command = commands.add_parser("watch", help="show the variables of an OPC UA server, such as the 3D line")
    command.add_argument("--url", default=opcua.DEFAULT_URL)
    command.add_argument("--once", action="store_true", help="read once instead of refreshing")
    command = commands.add_parser("fetch-rates", help="update the stored NBP exchange rates")
    command.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    command.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    if args.command == "summary":
        print(summary(args.path))
    elif args.command == "baseline":
        baseline.PATH.write_text(baseline.report(load(), range(1, args.runs + 1), lambda name: print(name, flush=True)))
        print(f"written to {baseline.PATH}")
    elif args.command == "validate":
        unknown = set(args.tests) - set(report_of_validation.TESTS)
        if unknown:
            sys.exit(f"error: no such test: {', '.join(sorted(unknown))}")
        report_of_validation.write(args.tests or list(report_of_validation.TESTS))
    elif args.command == "inspect":
        label = args.label or ("anomaly-dinov2" if args.method == "anomaly" else
                               args.model + ("-compared" if args.reference else "-alone"))  # fmt: skip
        label += "-cropped" if args.crop and not args.label else ""
        try:
            from opslab.vision.run import inspect

            data = args.data
            if args.crop:
                from opslab.vision.crop import cropped

                data = cropped(data, data.with_name(data.name + "-cropped"))
            print(inspect(data, label, args.method, args.model, args.url, args.reference))
        except ImportError:
            sys.exit("error: the vision libraries are not installed: uv sync --group vision")
        except (ValueError, RuntimeError, OSError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
    elif args.command == "finance":
        try:
            print(finance(load(), args.scenario, args.seed, last_day(args.until)))
        except ValueError as error:
            sys.exit(f"error: {error}")
    elif args.command == "up":
        try:
            company_up(args)
        except (ErpError, MesError, RuntimeError, ValueError, httpx.TransportError, subprocess.CalledProcessError) as e:
            sys.exit(f"error: {e}")
    elif args.command == "trace":
        follow(args.order)
    elif args.command == "snapshot":
        try:
            if args.action == "save":
                print(f"saved to {snapshot.save(args.name)}")
            else:
                moment = snapshot.restore(args.name)
                print(f"the company is back at {moment:%Y-%m-%d %H:%M}, and ERPNext's clock with it")
        except (RuntimeError, OSError, KeyError) as error:
            sys.exit(f"error: {error}")
    elif args.command == "mes-sync":
        try:
            mes_sync(args.line)
        except (ErpError, MesError, ValueError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
    elif args.command == "build-line":
        try:
            print(f"written to {factory.build(load(), args.line)}")
        except ValueError as error:
            sys.exit(f"error: {error}")
    elif args.command == "line" and args.live:
        try:
            session.run(args.line, args.every)
        except (ErpError, MesError, RuntimeError, ValueError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
    elif args.command == "line":
        try:
            app = factory.launch(args.line)
        except (RuntimeError, subprocess.CalledProcessError) as error:
            sys.exit(f"error: {error}")
        print("Accept opening the project and press Play. Signals appear here once OPC UA publishing is on:")
        print("Simulation > Controller Properties > Publish the program's variables (remembered afterwards).")
        record = historian.Recorder(args.line)

        def show(values: dict, changes: list) -> None:
            record(changes)
            if changes:
                print("\033[2J\033[H" + opcua.table(values), flush=True)

        try:
            asyncio.run(opcua.listen(opcua.DEFAULT_URL, lambda: app.poll() is None, show))
        except KeyboardInterrupt:
            app.terminate()
    elif args.command == "measure":
        try:
            line = factory.line_in_3d(load(), args.line)
            results = measure.compare(line, args.hours, args.seed)
            print(measure.report(*results))
            if args.save:
                print(f"\nsaved to {measure.save(line, *results, args.seed)}")
        except (ValueError, RuntimeError, OSError) as error:
            sys.exit(f"error: {error}")
    elif args.command == "watch":
        try:
            opcua.watch(args.url, once=args.once)
        except RuntimeError as error:
            sys.exit(f"error: {error}")
    elif args.command == "fetch-rates":
        print(f"{rates.fetch(args.start, args.end)} rates written to {rates.PATH}")
    elif args.command == "compare":
        try:
            scenarios = [load_scenario(name) for name in args.scenarios]
        except ValueError as error:
            sys.exit(f"error: {error}")
        until = last_day(args.until)
        print(f"average of {args.seeds} runs, {args.since} to {until}")
        print(compare(load(), scenarios, range(1, args.seeds + 1), until, args.since))
    else:
        try:
            if args.command == "advance":
                catch_up(args.to)
            elif args.command == "cutover":
                print(f"handed over; what the solution needs is in {integration.cutover(args.process)}")
            elif args.command == "live":
                print("\n" + integration.live(args.to, args.step, args.run, args.pause))
            elif args.command == "load-erp":
                Loader(Client(), load()).run()
            else:
                run_simulation(args)
        except (ErpError, RuntimeError, ValueError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
