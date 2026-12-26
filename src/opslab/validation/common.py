"""What the validation tests share: seeds, the clean base, measures from the event log, and the verdict."""

import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from statistics import mean, stdev

from opslab.profile import load
from opslab.sim.calendar import is_working_day
from opslab.sim.measures import measure
from opslab.sim.run import History
from opslab.sim.scenario import Scenario, load_scenario

SEEDS = range(301, 331)
MORE_SEEDS = range(331, 361)  # added once when a result is inconclusive
SINCE, UNTIL = date(2026, 3, 1), date(2026, 11, 30)
LINES = ("L1", "L2", "L3", "L4")
SPEED = 0.85  # of every line, so that breakdowns are not made up for by a faster one
WORKERS = 4  # runs side by side; more made the desktop unusable

enterprise = cache(load)


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def change(scenario: Scenario, sections: dict) -> Scenario:
    """A scenario with some of its figures replaced: {section: {name: value}}."""
    return scenario.model_copy(
        update={name: getattr(scenario, name).model_copy(update=values) for name, values in sections.items()}
    )


def clean(demand: float = 1.0, sections: dict | None = None) -> Scenario:
    """Nothing goes wrong and nothing gets in the way of what a test looks at: no clerk or buyer mistakes, no quoted
    demand, the same speed for every line, money and parts that never bind."""
    base = change(
        load_scenario("calm"),
        {
            "demand": {"season": [demand] * 12},
            "sales": {"quoted_share": 0},
            "production": {"performance": dict.fromkeys(LINES, SPEED), "use_measurements": False, "pace_spread": 0.1},
            "supply": {"credit_hold": True},
            "finance": {"opening_cash": 30_000_000},
            "policy": {
                "order_late": 0,
                "order_overlooked": 0,
                "order_mistyped": 0,
                "mail_late": 0,
                "mail_overlooked": 0,
                "part_safety_days": 60,
            },  # fmt: skip
        },
    )
    return change(base, sections or {})


def simulate(scenario: Scenario, seed: int, until: date = UNTIL, company=None):
    return History(company or enterprise(), seed, scenario, runs=None).run(until)


def daily(scenario: Scenario, seed: int, look, until: date = UNTIL, company=None):
    """A run taken a day at a time, with `look(day, run)` at the end of each."""
    history = History(company or enterprise(), seed, scenario, runs=None)
    for day in days(date(2026, 1, 1), until):
        run = history.run(day)
        look(day, run)
    return run


def measures(events, since: date = SINCE, until: date = UNTIL, company=None) -> dict:
    return measure(company or enterprise(), events, until, since)


# From the event log


def orders(events, since: date = SINCE, until: date = UNTIL) -> list[tuple[str, date, date | None]]:
    """(product, day due, day complete or None) of every order due in the period."""
    wanted, shipped = {}, {}
    for e in events:
        if e.activity == "sales order received" and since <= e.data["due"] <= until:
            wanted[e.case] = e.data["product"], e.data["due"]
        elif e.activity == "goods shipped" and e.data.get("complete", True) and e.time.date() <= until:
            shipped[e.case] = e.time.date()
    return [(product, due, shipped.get(case)) for case, (product, due) in wanted.items()]


def days_late(order, until: date = UNTIL) -> int:
    """Of one order; an order not shipped is late up to the last day."""
    _, due, shipped = order
    return max(0, ((shipped or until) - due).days)


def mean_late(events, products=None, since: date = SINCE, until: date = UNTIL) -> float:
    late = [days_late(o, until) for o in orders(events, since, until) if not products or o[0] in products]
    return mean(late) if late else 0.0


def line_hours(events, since: date = SINCE, until: date = UNTIL) -> dict[str, dict[str, float]]:
    """By line: hours running, broken down, in maintenance and changing over, and the hours it is staffed."""
    company = enterprise()
    total = {line.id: dict.fromkeys(("running", "broken", "serviced", "changing"), 0.0) for line in company.lines}
    for e in events:
        data, day = e.data, e.time.date()
        if e.activity in ("production finished", "production reported"):
            for a, b in data["segments"]:
                if since <= a.date() <= until:
                    total[e.actor]["running"] += (b - a).total_seconds() / 3600
        elif since <= day <= until:
            if e.activity == "line repaired":
                total[data["line"]]["broken"] += data["hours"]
            elif e.activity == "maintenance finished":
                total[data["line"]]["serviced"] += data["hours"]
            elif e.activity == "line changed over":
                total[e.actor]["changing"] += data["hours"]
    working = sum(is_working_day(d) for d in days(since, until))
    for line in company.lines:
        total[line.id]["staffed"] = working * line.shifts * company.company.hours_per_shift
    return total


def load_of(hours: dict[str, float]) -> float:
    return (hours["running"] + hours["broken"] + hours["serviced"] + hours["changing"]) / hours["staffed"]


def products_of(line: str) -> list[str]:
    return [p.id for p in enterprise().products if p.line == line]


def interpolate(x: float, points: list[tuple[float, float]]) -> float:
    """Straight lines between the points, in order of x, carried on beyond the last two at either end."""
    points = sorted(points)
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        if x <= x1 or (x1, y1) == points[-1]:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


# Running and judging


def run_all(function, arguments: list[tuple], workers: int = WORKERS) -> list:
    """On a few cores and at low priority: whoever is at the machine comes first."""
    with ProcessPoolExecutor(workers, initializer=os.nice, initargs=(19,)) as pool:
        return list(pool.map(function, *zip(*arguments, strict=True), chunksize=1))


@dataclass(frozen=True)
class Criterion:
    """One thing that has to hold. `values` has one number per seed, above 0 when it holds; a single value is a
    check with nothing random left in it."""

    name: str
    values: list[float]
    note: str = ""

    def interval(self) -> tuple[float, float, float]:
        middle = mean(self.values)
        if len(self.values) < 2:
            return middle, middle, middle
        t = 2.045 if len(self.values) <= 30 else 2.001  # 95%, 29 and 59 degrees of freedom
        half = t * stdev(self.values) / len(self.values) ** 0.5
        return middle, middle - half, middle + half

    @property
    def verdict(self) -> str:
        _, low, high = self.interval()
        return "pass" if low > 0 else "fail" if high <= 0 else "inconclusive"


@dataclass
class Result:
    test: str
    title: str
    criteria: list[Criterion]
    tables: list[tuple[list[str], list[list]]]  # (header, rows), for the report
    seeds: str = ""
    remarks: tuple = ()

    @property
    def verdict(self) -> str:
        verdicts = {c.verdict for c in self.criteria if not c.name.startswith(("value", "robust"))}
        return "fail" if "fail" in verdicts else "inconclusive" if "inconclusive" in verdicts else "pass"


def with_more_seeds(function) -> Result:
    """Run a test on the usual seeds, and once more with as many again if something is left inconclusive."""
    result = function(list(SEEDS))
    seeds = f"{SEEDS[0]} to {SEEDS[-1]}"
    if any(c.verdict == "inconclusive" for c in result.criteria):
        result = function([*SEEDS, *MORE_SEEDS])
        seeds = f"{SEEDS[0]} to {MORE_SEEDS[-1]} (doubled once)"
    result.seeds = seeds
    return result


def counted(events, activity: str) -> Counter:
    return Counter(e.case for e in events if e.activity == activity)
