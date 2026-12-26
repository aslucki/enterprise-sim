"""T1: lateness rises steeply near full load, and long stoppages hurt more than short ones."""

from statistics import mean

from opslab.validation import common
from opslab.validation.common import LINES, Criterion, Result, interpolate

DEMAND = tuple(round(0.70 + 0.05 * i, 2) for i in range(12))  # times the plan
STOPPAGES = {"short": (60, 4), "long": (600, 40), "none": (0, 0)}  # running hours between, hours of repair
AT = (0.80, 0.85, 0.90, 0.95)
OEM_LEAD_DAYS = 5
FAILS_ABOVE = 0.5  # mean days late of the OEM's orders


def _scenario(demand: float, regime: str, scale: float):
    between, repair = STOPPAGES[regime]
    sections = {"production": {"hours_between_breakdowns": between / scale, "repair_hours": repair}}
    if regime == "none":
        sections["demand"] = {"spread": 0}
        sections["production"]["pace_spread"] = 0
    return common.clean(demand, sections)


def _one(seed: int, demand: float, regime: str, scale: float) -> dict:
    run = common.simulate(_scenario(demand, regime, scale), seed)
    hours = common.line_hours(run.events)
    company = common.enterprise()
    oem = {p for c in company.customers if c.segment == "oem" for p in c.demand}
    orders = common.orders(run.events)
    result = {}
    for line in LINES:
        own = common.products_of(line)
        late = [common.days_late(o) for o in orders if o[0] in own]
        late_oem = [common.days_late(o) for o in orders if o[0] in own and o[0] in oem]
        result[line] = common.load_of(hours[line]), mean(late), mean(late_oem) if late_oem else None
    return result


def _curve(results: dict, seed: int, regime: str, scale: float, line: str) -> list[tuple[float, float]]:
    """(load, lateness) at each demand level; load never falls as demand rises."""
    points, highest = [], 0.0
    for demand in DEMAND:
        load, late, _ = results[seed, demand, regime, scale][line]
        highest = max(highest + 1e-9, load)
        points.append((highest, late))
    return points


def _late_at(results, seed, regime, scale) -> dict[float, float]:
    curves = [_curve(results, seed, regime, scale, line) for line in LINES]
    return {at: mean(interpolate(at, curve) for curve in curves) for at in AT}


def _kingman_fails(regime: str, line) -> float:
    """The load at which a queue of one-day lots would pass the OEM's lead time."""
    between, repair = STOPPAGES[regime]
    day = line.shifts * common.enterprise().company.hours_per_shift
    up = between / (between + repair)
    variability = 2 * up * (1 - up) * repair / day  # preemptive outages with exponential repairs, no other
    ratio = OEM_LEAD_DAYS / ((1 + variability) / 2)
    return ratio / (1 + ratio)


def _sim_fails(results, seed, regime, line: str) -> float:
    points, highest = [], 0.0
    for demand in DEMAND:
        load, _, late = results[seed, demand, regime, 1.0][line]
        highest = max(highest, load)
        points.append((highest, late))
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        if y0 <= FAILS_ABOVE < y1:
            return x0 + (x1 - x0) * (FAILS_ABOVE - y0) / (y1 - y0)
    return highest  # never failed within the range


def t1(seeds: list[int]) -> Result:
    wanted = [(s, d, r, 1.0) for r in STOPPAGES for d in DEMAND for s in seeds]
    wanted += [(s, d, r, k) for k in (0.5, 1.5) for r in ("short", "long") for d in DEMAND for s in seeds]
    results = dict(zip(wanted, common.run_all(_one, wanted), strict=True))
    lates = {(s, r, k): _late_at(results, s, r, k) for s, d, r, k in wanted if d == DEMAND[0]}

    def steep(s, k=1.0):
        late = lates[s, "short", k]
        return late[0.95] - late[0.90] - 3 * (late[0.85] - late[0.80])

    def longer(s, k=1.0, times=1.5):
        top = lambda regime: (lates[s, regime, k][0.90] + lates[s, regime, k][0.95]) / 2  # noqa: E731
        return top("long") - times * top("short")

    company = common.enterprise()
    oem_lines = [line for line in company.lines if line.id in ("L1", "L2", "L3")]
    gap = [
        mean(abs(_sim_fails(results, s, "short", li.id) - _kingman_fails("short", li)) for li in oem_lines)
        for s in seeds
    ]
    criteria = [
        Criterion("a: lateness gained from 90 to 95% load is 3 times that from 80 to 85%", [steep(s) for s in seeds]),
        Criterion("b: long stoppages give 1.5 times the lateness of short ones", [longer(s) for s in seeds]),
        Criterion("c: control, no lateness up to 95% load", [0.05 - lates[s, "none", 1.0][0.95] for s in seeds]),
        Criterion("value: the OEM fails 5 points of load or more from Kingman's figure", [g - 0.05 for g in gap]),
    ]
    for k in (0.5, 1.5):

        def shape(s, k=k):
            late = lates[s, "short", k]
            return late[0.95] - late[0.90] - (late[0.85] - late[0.80])

        criteria += [
            Criterion(f"robust, stoppages x{k}: steeper near full load", [shape(s) for s in seeds]),
            Criterion(f"robust, stoppages x{k}: long worse than short", [longer(s, k, 1.0) for s in seeds]),
        ]
    rows = [[regime, *(f"{mean(lates[s, regime, 1.0][at] for s in seeds):.2f}" for at in AT)] for regime in STOPPAGES]
    ranges = [
        [line, f"{mean(results[s, DEMAND[0], 'short', 1.0][line][0] for s in seeds):.0%}",
         f"{mean(results[s, DEMAND[-1], 'short', 1.0][line][0] for s in seeds):.0%}",
         *((f"{mean(_sim_fails(results, s, 'short', line) for s in seeds):.0%}",
            f"{_kingman_fails('short', next(li for li in company.lines if li.id == line)):.0%}")
           if line != "L4" else ("no OEM product", "-"))]
        for line in LINES
    ]  # fmt: skip
    tables = [
        (["Mean days late at load", "80%", "85%", "90%", "95%"], rows),
        (["Line", "Load at demand x0.70", "at x1.25", "OEM fails at", "Kingman"], ranges),
    ]
    return Result("T1", "Lateness near full load", criteria, tables)
