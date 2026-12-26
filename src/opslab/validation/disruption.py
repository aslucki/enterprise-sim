"""T2: a supply stop is absorbed, then bites, and outlasts itself; cheap parts can hurt as much as dear ones."""

from collections import Counter
from datetime import date, timedelta
from statistics import mean, median

from opslab import economics
from opslab.sim.calendar import is_working_day, working_days_between
from opslab.sim.scenario import Outage
from opslab.validation import common
from opslab.validation.common import LINES, UNTIL, Criterion, Result

STOP = date(2026, 5, 4)
WEEKS = (0, 1, 2, 3, 4, 6, 8)
LONG, PART_WEEKS = 8, 4
MOTORS = ("motor-micro", "motor-drive")
CONTROL_DAYS = 60  # twelve weeks of safety stock


def _scenario(stopped: str, weeks: float, safety: float = 0, part: str = ""):
    outages = []
    if weeks:
        outages = [Outage(supplier=stopped, **{"from": STOP, "to": STOP + timedelta(days=round(7 * weeks) - 1)})]
    sections = {
        "supply": {"outages": outages},
        "policy": {
            "second_source": False,
            "expedite": False,
            "part_safety_days": 10,
            "part_safety_days_by_part": {part: safety} if safety else {},
        },  # fmt: skip
    }
    return common.clean(1.05, sections)


def own_suppliers():
    """The same company with a supplier for each part, so that one part can be stopped alone."""
    company = common.enterprise()
    known = {s.id: s for s in company.suppliers}
    suppliers = list(company.suppliers) + [
        known[p.supplier].model_copy(
            update={"id": f"{p.supplier}-{p.id}", "email": f"{p.id}@{known[p.supplier].email.split('@')[1]}"}
        )
        for p in company.parts
    ]
    parts = [p.model_copy(update={"supplier": f"{p.supplier}-{p.id}"}) for p in company.parts]
    return company.model_copy(update={"suppliers": suppliers, "parts": parts})


def _overdue_by_week(events) -> Counter:
    """Order-days past due, by the week they fall in."""
    total: Counter = Counter()
    for _, due, shipped in common.orders(events):
        day = due
        while day < min(shipped or UNTIL, UNTIL):
            day += timedelta(days=1)
            total[(day - STOP).days // 7] += 1
    return total


def _summary(run) -> dict:
    events = run.events
    result = {
        "overdue": _overdue_by_week(events),
        "late_days": sum(common.days_late(o) for o in common.orders(events)),
        "oem": common.measures(events)["on_time_oem"],
        "by_product": Counter(),
    }
    for order in common.orders(events):
        result["by_product"][order[0]] += common.days_late(order)
    return result


def _sweep(seed: int, weeks: float, safety: int) -> dict:
    """The motor supplier stops; taken a day at a time to see the stock at the stop and the first line to stand."""
    bom = {p.id: p.bom for p in common.enterprise().products}
    seen: dict = {"stock": None, "first": None}
    scenario = _scenario("S01", weeks)
    if safety:
        scenario = common.change(scenario, {"policy": {"part_safety_days_by_part": dict.fromkeys(MOTORS, safety)}})

    def look(day, run):
        plant, company = run.sim.world.plant, run.sim.company
        if day == STOP - timedelta(days=1):
            seen["stock"] = {part: plant.part_stock[part] for part in MOTORS}
        if day >= STOP and seen["first"] is None and is_working_day(day):
            for line in LINES:
                for work in company.queued(line):
                    if any(plant.part_stock[p] < n * work.qty for p, n in bom[work.product].items() if p in MOTORS):
                        seen["first"] = day
                        return

    run = common.daily(scenario, seed, look)
    used: Counter = Counter()
    for e in run.events:
        if e.activity == "production started" and e.time.date() >= common.SINCE:
            for part in MOTORS:
                used[part] += sum(qty for _, qty in e.data["lots"].get(part, []))
    working = sum(is_working_day(d) for d in common.days(common.SINCE, UNTIL))
    restart = STOP + timedelta(days=round(7 * weeks))
    return _summary(run) | {
        "stock": seen["stock"],
        "daily": {part: used[part] / working for part in MOTORS},
        "first": working_days_between(STOP - timedelta(days=1), seen["first"]) if seen["first"] else None,
        "while_stopped": common.line_hours(run.events, STOP, restart - timedelta(days=1)) if weeks else {},
        "all_year": common.line_hours(run.events, common.SINCE, UNTIL),
    }


def _part(seed: int, part: str, weeks: float, safety: int) -> dict:
    company = own_suppliers()
    supplier = next((p.supplier for p in company.parts if p.id == part), "")
    scenario = _scenario(supplier, weeks, safety, part)
    return _summary(common.simulate(scenario, seed, company=company))


def _recovery(stopped: dict, twin: dict, weeks: int) -> int:
    """Weeks after the restart until weekly lateness is back to the twin's."""
    excess = {w: stopped["overdue"][w] - twin["overdue"][w] for w in set(stopped["overdue"]) | set(twin["overdue"])}
    peak = max([*excess.values(), 0])
    behind = [w for w, x in excess.items() if w >= weeks and x > 0.05 * max(twin["overdue"][w], peak)]
    return max(behind) - weeks + 1 if behind else 0


def _calculated_recovery(seed_runs: dict, weeks: int, factor_days: int) -> float:
    """Line time lost while the parts were missing, over the line time that is spare in a week."""
    stopped, twin = seed_runs[weeks], seed_runs[0]
    hours_weeks = factor_days / 5
    result = 0.0
    for line in ("L1", "L3", "L4"):
        during = stopped["while_stopped"][line]
        year = twin["all_year"][line]
        usual = (year["running"] + year["broken"] + year["serviced"]) / year["staffed"]
        lost = max(0.0, usual * during["staffed"] - during["running"])
        spare = (year["staffed"] - year["running"]) / (year["staffed"] / (during["staffed"] / hours_weeks))
        if lost > 0 and spare > 0:
            result = max(result, lost / spare)
    return result


def t2(seeds: list[int]) -> Result:
    company = common.enterprise()
    parts = [p.id for p in company.parts]
    lengths = sorted({*WEEKS, LONG * 0.5, LONG * 1.5})
    sweep_args = [(s, w, 0) for w in lengths for s in seeds] + [(s, PART_WEEKS, CONTROL_DAYS) for s in seeds]
    swept = dict(zip(sweep_args, common.run_all(_sweep, sweep_args), strict=True))
    part_args = [(s, p, w, 0) for p in parts for w in (0, PART_WEEKS) for s in seeds]
    alone = dict(zip(part_args, common.run_all(_part, part_args), strict=True))

    first_gap, short_change, recovery_gap, value_gap, control = [], [], [], [], []
    rows, recoveries = [], {w: [] for w in lengths if w}
    for s in seeds:
        twin = swept[s, 0, 0]
        long = swept[s, LONG, 0]
        cover = min(long["stock"][p] / long["daily"][p] for p in MOTORS)
        first_gap.append(3 - abs((long["first"] or 200) - cover))
        shorter = [swept[s, w, 0] for w in WEEKS if w and w * 5 < cover]
        worst = max((abs(run["oem"] - twin["oem"]) for run in shorter), default=0.0)
        short_change.append(0.01 - worst)
        runs = {w: swept[s, w, 0] for w in lengths}
        sim = _recovery(long, twin, LONG)
        calculated = _calculated_recovery(runs, LONG, LONG * 5)
        recovery_gap.append(0.3 - abs(sim - calculated) / calculated if calculated else -1.0)
        value_gap.append(abs(sim - calculated) / calculated - 0.3 if calculated else 1.0)
        control.append(0.01 - abs(swept[s, PART_WEEKS, CONTROL_DAYS]["oem"] - twin["oem"]))
        for w in recoveries:
            recoveries[w].append((_recovery(runs[w], twin, round(w)), _calculated_recovery(runs, w, round(w * 5))))
        rows.append((cover, long["first"], sim, calculated))

    demand = economics.demand(company)
    spend = {
        p.id: p.price * sum(demand[product.id] * product.bom.get(p.id, 0) for product in company.products)
        for p in company.parts
    }
    cheap = sorted(parts, key=spend.get)[:5]
    harm_by_seed = [
        {p: alone[s, p, PART_WEEKS, 0]["late_days"] - alone[s, p, 0, 0]["late_days"] for p in parts} for s in seeds
    ]
    cheap_high = [sum(harm[p] > median(harm.values()) for p in cheap) - 1.5 for harm in harm_by_seed]
    harm = {p: mean(h[p] for h in harm_by_seed) for p in parts}

    criteria = [
        Criterion("a: the first line stops within 3 working days of stock over daily use", first_gap),
        Criterion("b: stops shorter than the cover change OEM on time by under 1 point", short_change),
        Criterion("c: recovery within 30% of line time lost over spare line time", recovery_gap),
        Criterion("d: two of the five parts we spend least on are in the upper half by harm", cheap_high),
        Criterion("e: control, twelve weeks of stock and a 4-week stop does nothing", control),
        Criterion("value: recovery differs from the calculation by over 30%", value_gap),
    ]
    for short, long_, factor in ((LONG * 0.5, LONG, 0.5), (LONG, LONG * 1.5, 1.5)):
        more = [swept[s, long_, 0]["late_days"] - swept[s, short, 0]["late_days"] for s in seeds]
        criteria.append(
            Criterion(f"robust, stop x{factor}: the longer stop adds more lateness", [float(x) for x in more])
        )
    cover_rows = [
        [
            f"{mean(r[0] for r in rows):.1f}",
            f"{mean(r[1] or 200 for r in rows):.1f}",
            f"{mean(r[2] for r in rows):.1f}",
            f"{mean(r[3] for r in rows):.1f}",
        ]
    ]
    sweep_rows = [
        [w, f"{mean(swept[s, w, 0]['oem'] for s in seeds):.0%}",
         f"{mean(swept[s, w, 0]['late_days'] - swept[s, 0, 0]['late_days'] for s in seeds):,.0f}",
         f"{mean(a for a, _ in recoveries[w]):.1f}" if w else "-",
         f"{mean(b for _, b in recoveries[w]):.1f}" if w else "-"]
        for w in lengths
    ]  # fmt: skip
    part_rows = [
        [p, f"{spend[p] / 1e3:,.0f}", f"{harm[p]:,.0f}"] for p in sorted(parts, key=harm.get, reverse=True)[:10]
    ]
    tables = [
        (
            ["Stock cover at the stop, working days", "First line stands after", "Recovery, weeks", "Calculated"],
            cover_rows,
        ),  # fmt: skip
        (["Motor stop, weeks", "OEM on time", "Added late order-days", "Recovery, weeks", "Calculated"], sweep_rows),
        (["Part stopped 4 weeks (worst ten)", "Spend a year, EUR k", "Added late order-days"], part_rows),
    ]
    return Result(
        "T2", "A supply stop", criteria, tables, remarks=(f"Five cheapest parts by spend: {', '.join(cheap)}.",)
    )
