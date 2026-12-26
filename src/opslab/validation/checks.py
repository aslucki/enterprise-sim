"""Checks with a known answer: stock adds up (K1) and maintenance matches its formula (K2)."""

from collections import Counter, deque
from datetime import date
from statistics import mean

from opslab.sim.scenario import load_scenario
from opslab.validation import common
from opslab.validation.common import SINCE, UNTIL, Criterion, Result

FACTORS = (0.5, 1, 1.5, 2, 3, 4)
BETWEEN, REPAIR, MAJOR, MAJOR_HOURS = 60, 3, 0.06, 20


def _stock(seed: int) -> dict[str, tuple[float, float]]:
    """By product: stock as sampled from the plant, and as the lots in the log add up."""
    sampled: dict[str, list[float]] = {}

    def look(day, run):
        if day >= SINCE:
            for product, qty in run.sim.world.plant.finished.items():
                sampled.setdefault(product, []).append(qty)

    run = common.daily(load_scenario("baseline"), seed, look)
    window = len(next(iter(sampled.values())))
    spent: Counter = Counter()  # unit-days in stock within the window, by product
    held: dict[str, dict[str, deque]] = {}  # product, lot: [quantity, day it came in]

    def add(product, lot, qty, day):
        held.setdefault(product, {}).setdefault(lot, deque()).append([qty, day])

    def time_in_window(since: date, until: date) -> int:
        """Ends of day that a unit present from `since` and gone on `until` was counted."""
        return max(0, (min(until, date.fromordinal(UNTIL.toordinal() + 1)) - max(since, SINCE)).days)

    sent: dict[tuple, list] = {}  # by order and entry: what the last shipment took, lot by lot
    for e in run.events:
        data, day = e.data, e.time.date()
        match e.activity:
            case "opening balances":
                for product, qty in data["finished"].items():
                    add(product, "OPENING", qty, day)
            case "production finished":
                before = data.get("booked", {"qty": 0, "scrap": 0})
                add(data["product"], e.case, data["qty"] - data["scrap"] - before["qty"] + before["scrap"], day)
            case "goods returned":
                # What the customer did not keep is the end of what was taken, and goes back to the front.
                kept = sent[e.case, data.get("entry", e.case)]
                units = data["qty"]
                for lot, qty in reversed(kept):
                    back = min(qty, units)
                    if back > 1e-6:
                        held[data["product"]].setdefault(lot, deque()).appendleft([back, day])
                    units -= back
            case "goods shipped":
                product = data["product"]
                sent[e.case, data.get("entry", e.case)] = data["lots"]
                for lot, qty in data["lots"]:
                    queue = held[product][lot]
                    while qty > 1e-6 and queue:
                        taken = min(qty, queue[0][0])
                        spent[product] += taken * time_in_window(queue[0][1], day)
                        queue[0][0] -= taken
                        qty -= taken
                        if queue[0][0] <= 1e-6:
                            queue.popleft()
    for product, lots in held.items():
        for queue in lots.values():
            spent[product] += sum(qty * time_in_window(since, date.max) for qty, since in queue)
    return {product: (mean(values), spent[product] / window) for product, values in sampled.items()}


def k1(seeds: list[int]) -> Result:
    results = common.run_all(_stock, [(s,) for s in seeds])
    worst: dict[str, float] = {}
    average: dict[str, list] = {}
    for result in results:
        for product, (sampled, logged) in result.items():
            error = abs(sampled - logged) / max(1.0, sampled)
            worst[product] = max(worst.get(product, 0), error)
            average.setdefault(product, []).append((sampled, logged))
    rows = [
        [p, f"{mean(a for a, _ in v):,.0f}", f"{mean(b for _, b in v):,.0f}", f"{worst[p]:.2%}"]
        for p, v in average.items()
    ]
    criteria = [Criterion("within 2% for every product and seed", [0.02 - max(worst.values())])]
    return Result("K1", "Stock adds up", criteria, [(["Product", "Sampled", "From the log", "Worst gap"], rows)])


def _maintenance(seed: int, factor: float) -> dict:
    production = {"hours_between_breakdowns": BETWEEN, "repair_hours": REPAIR,
                  "major_repair_probability": MAJOR, "major_repair_hours": MAJOR_HOURS}  # fmt: skip
    scenario = common.clean(sections={"production": production, "policy": {"service_interval_factor": factor}})
    run = common.simulate(scenario, seed)
    hours = common.line_hours(run.events)
    lost = sum(h["broken"] + h["serviced"] for h in hours.values())
    running = sum(h["running"] for h in hours.values())
    formula = 0.0
    mean_repair = REPAIR + MAJOR * (MAJOR_HOURS - REPAIR)
    for line in common.enterprise().lines:
        for station in line.stations:
            planned = station.service_every * factor
            done = sum(
                e.activity == "maintenance finished" and e.data["station"] == station.id and e.time.date() >= SINCE
                for e in run.events
            )
            interval = hours[line.id]["running"] / done if done else planned
            expected = station.service_hours / interval if done else 0.0
            expected += (
                mean_repair
                * station.failure_share
                / BETWEEN
                * (0.5 + (interval if done else hours[line.id]["running"]) / (2 * station.service_every))
            )
            formula += expected * hours[line.id]["running"]
    return {"lost": lost / running, "formula": formula / running}


def k2(seeds: list[int]) -> Result:
    results = common.run_all(_maintenance, [(s, f) for f in FACTORS for s in seeds])
    rows, gaps, measured, predicted = [], [], [], []
    for i, factor in enumerate(FACTORS):
        level = results[i * len(seeds) : (i + 1) * len(seeds)]
        lost, formula = mean(r["lost"] for r in level), mean(r["formula"] for r in level)
        measured.append(lost)
        predicted.append(formula)
        gaps.append(abs(lost - formula) / formula)
        rows.append([factor, f"{lost:.4f}", f"{formula:.4f}", f"{(lost - formula) / formula:+.1%}"])
    best, expected = measured.index(min(measured)), predicted.index(min(predicted))
    criteria = [
        Criterion("hours lost within 10% of the formula at every level", [0.10 - max(gaps)]),
        Criterion("lowest level within one step of the formula's", [1.5 - abs(best - expected)]),
    ]
    header = ["Service interval factor", "Hours lost per running hour", "Formula", "Gap"]
    return Result("K2", "Maintenance matches its formula", criteria, [(header, rows)])
