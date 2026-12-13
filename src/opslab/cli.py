import argparse
import sys
from datetime import date
from pathlib import Path

import httpx

from opslab import economics, rates
from opslab.erp.actions import Books
from opslab.erp.book import Booker
from opslab.erp.client import Client, ErpError
from opslab.erp.load import Loader
from opslab.profile import DEFAULT_PATH, load
from opslab.sim.run import report, simulate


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


def run_simulation(args) -> None:
    enterprise = load()
    last_rate = rates.last_covered(rates.load())
    if not date(2026, 1, 1) <= args.until <= min(last_rate, date(2026, 12, 31)):
        sys.exit(f"error: --until must lie in 2026 and not after {last_rate}, the last day with an exchange rate")
    books = None
    if not args.no_erp:
        books = Books(Client(), enterprise)
        if books.has_postings():
            raise RuntimeError("ERPNext already has postings: run infra/erpnext/reset.sh and load-erp first")
    world, path = simulate(enterprise, args.until, args.seed, book=Booker(books) if books else None)
    print("\n" + report(world, args.until))
    if books:
        names = {a.number: a.name for a in enterprise.accounts}
        print("\nERPNext balances, PLN (debit positive)")
        for number, balance in books.balances().items():
            print(f"  {number}  {names[number]:45}{balance:16,.2f}")
    print(f"\nEvent log: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="opslab")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("summary", help="check the enterprise definition and print what it implies")
    command.add_argument("--path", type=Path, default=DEFAULT_PATH)
    commands.add_parser("load-erp", help="load the enterprise definition into the running ERPNext")
    command = commands.add_parser("simulate", help="run the company from 1 January 2026 and book it in ERPNext")
    command.add_argument("--until", type=date.fromisoformat, default=date(2026, 3, 31))
    command.add_argument("--seed", type=int, default=1, help="the same seed gives the same run")
    command.add_argument("--no-erp", action="store_true", help="only simulate, without ERPNext (seconds)")
    command = commands.add_parser("fetch-rates", help="update the stored NBP exchange rates")
    command.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    command.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    if args.command == "summary":
        print(summary(args.path))
    elif args.command == "fetch-rates":
        print(f"{rates.fetch(args.start, args.end)} rates written to {rates.PATH}")
    else:
        try:
            if args.command == "load-erp":
                Loader(Client(), load()).run()
            else:
                run_simulation(args)
        except (ErpError, RuntimeError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
