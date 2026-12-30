"""Does the simulated company behave like a company: its books add up, it reacts to trouble the way expected and
leaves alone what the trouble should not touch. Run with `uv run python -m opslab.validation.behaviour`."""

from collections import Counter
from datetime import date
from statistics import mean

from opslab.sim.scenario import load_scenario
from opslab.validation import common
from opslab.validation.common import Criterion, change, enterprise, measures, run_all, simulate

SEEDS = range(601, 631)
UP, DOWN, SAME = "up", "down", "unchanged"
STOP = date(2026, 9, 1)
SHOWS = ("lines wait", "OEM orders late", "penalties booked")

# What is expected of each circumstance, against the baseline year.
PREDICTIONS = {
    "demand +20%": {"revenue": UP, "on_time_own": DOWN, "penalties": UP, "breakdown_hours": UP, "leavers": SAME},
    "breakdowns twice as often": {"breakdown_hours": UP, "on_time_own": DOWN, "leavers": SAME, "late_deliveries": SAME},
    "motor supplier stops": {"waiting_hours": UP, "on_time_oem": DOWN, "penalties": UP, "urgency_cost": UP,
                             "profit_after_holding": DOWN, "leavers": SAME, "breakdown_hours": SAME},
    "tight labour market": {"leavers": UP, "filled": DOWN, "on_time_own": DOWN, "late_deliveries": SAME},
    "little cash": {"lowest_cash": DOWN, "interest": UP, "postponed": UP, "leavers": SAME, "breakdown_hours": SAME},
    "nothing goes wrong": {"on_time_own": UP, "waiting_hours": DOWN, "scrapped": DOWN, "complaints": DOWN,
                           "profit_after_holding": UP},
    "nobody looks for causes": {"scrapped": UP, "complaints": UP, "profit_after_holding": DOWN, "leavers": SAME,
                                "breakdown_hours": SAME},
}  # fmt: skip


def circumstance(name: str):
    base = load_scenario("baseline")
    match name:
        case "demand +20%":
            return change(base, {"demand": {"season": [s * 1.2 for s in base.demand.season]}})
        case "breakdowns twice as often":
            return change(base, {"production": {"hours_between_breakdowns": 30}})
        case "motor supplier stops":
            return load_scenario("motor-crisis")
        case "tight labour market":
            return load_scenario("labour-shortage")
        case "little cash":
            return load_scenario("tight-cash")
        case "nothing goes wrong":
            return load_scenario("calm")
        case "nobody looks for causes":
            return change(base, {"policy": {"corrective_actions": False}})
    return base


def balances(run) -> dict[str, float]:
    """The largest gap between what one department's events say and what another holds."""
    company = enterprise()
    bom = {p.id: p.bom for p in company.products}
    plant = run.sim.world.plant
    parts, finished, ordered = Counter(), Counter(), {}
    received, complete, cancelled = set(), set(), set()
    for e in run.events:
        data = e.data
        match e.activity:
            case "opening balances":
                parts.update(data["parts"])
                finished.update(data["finished"])
            case "purchase order sent":
                ordered[e.case] = data
            case "goods received":
                delivered = data.get("delivered") or ordered[data.get("order", e.case)]["quantities"]
                for part, qty in delivered.items():
                    parts[part] += qty - data["rejected"].get(part, 0)
            case "production started":
                for part, per_unit in bom[data["product"]].items():
                    parts[part] -= per_unit * data["qty"]
            case "production finished":
                before = data.get("booked", {"qty": 0, "scrap": 0})
                finished[data["product"]] += data["qty"] - data["scrap"] - before["qty"] + before["scrap"]
            case "production reported":
                finished[data["product"]] += data["qty"] - data["scrap"]
            case "goods shipped":
                finished[data["product"]] -= data["qty"]
                if data.get("complete", True):
                    complete.add(e.case)
            case "goods returned":
                finished[data["product"]] += data["qty"]
            case "sales order received":
                received.add(e.case)
            case "order cancelled":
                cancelled.add(e.case)
    open_orders = {o.id.split("/")[0] for o in run.sim.company.sales.book if not o.shipped}
    unread = received - set(run.sim.company.sales.entries)
    return {
        "parts": max(abs(parts[p] - q) for p, q in plant.part_stock.items()),
        "finished goods": max(abs(finished[p] - q) for p, q in plant.finished.items()),
        "orders unaccounted for": len(received - complete - cancelled - open_orders - unread),
        "cash": abs(measures(run.events)["cash"] - run.sim.company.finance.money.cash),
    }


def weekly(run) -> dict[str, Counter]:
    """By week counted from the day of the stop: hours lines waited for parts, days of OEM lateness at shipment and
    penalties booked."""
    segment = {c.id: c.segment for c in enterprise().customers}
    out = {key: Counter() for key in SHOWS}
    for e in run.events:
        data, week = e.data, (e.time.date() - STOP).days // 7
        if e.activity == "line waited for parts":
            out["lines wait"][week] += data["hours"]
        elif e.activity == "goods shipped" and segment[data["customer"]] == "oem":
            out["OEM orders late"][week] += data["days_late"]
        elif e.activity == "monthly costs booked":
            out["penalties booked"][week] += data["costs"]["penalties"]
    return out


def _one(seed: int, name: str) -> dict:
    run = simulate(circumstance(name), seed)
    out = {"measures": measures(run.events), "balances": balances(run)}
    if name in ("baseline", "motor supplier stops"):
        out["weekly"] = weekly(run)
    return out


def main() -> None:
    names = ["baseline", *PREDICTIONS]
    wanted = [(s, n) for n in names for s in SEEDS]
    results = dict(zip(wanted, run_all(_one, wanted), strict=True))

    print("## A1. Balances, largest gap over all runs")
    for key in results[SEEDS[0], "baseline"]["balances"]:
        print(f"{key:24} {max(r['balances'][key] for r in results.values()):,.3f}   runs {len(results)}")

    print("\n## A2. Direction\n| Circumstance | Measure | Expected | Baseline | Change (95% interval) | |")
    held = Counter()
    for name, expected in PREDICTIONS.items():
        for key, way in expected.items():
            values = [results[s, name]["measures"][key] - results[s, "baseline"]["measures"][key] for s in SEEDS]
            middle, low, high = Criterion("", values).interval()
            base = mean(results[s, "baseline"]["measures"][key] for s in SEEDS)
            ok = {UP: low > 0, DOWN: high < 0, SAME: max(abs(low), abs(high)) <= 0.05 * abs(base)}[way]
            held[way == SAME, ok] += 1
            span = f"{middle:+,.3f} ({low:+,.3f} to {high:+,.3f})"
            print(f"| {name} | {key} | {way} | {base:,.3f} | {span} | {'yes' if ok else 'NO'} |")
    print(f"changes as expected {held[False, True]} of {held[False, True] + held[False, False]}")
    print(f"left alone as expected {held[True, True]} of {held[True, True] + held[True, False]}")

    print("\n## A3. Motor stop: first week, from 1 September, in which the stop adds to each (95% interval above 0)")
    for key in SHOWS:
        found = None
        for week in range(-30, 14):
            values = [
                results[s, "motor supplier stops"]["weekly"][key][week] - results[s, "baseline"]["weekly"][key][week]
                for s in SEEDS
            ]
            if Criterion("", values).interval()[1] > 0:
                found = week
                break
        print(f"{key:20} week {found}")


if __name__ == "__main__":
    common.enterprise()
    main()
