"""T6: batches can be too small and too large."""

from statistics import mean

from opslab.validation import common
from opslab.validation.common import LINES, Criterion, Result

BATCHES = (0.1, 0.25, 0.5, 1, 2, 4)  # days of line time
CHANGEOVERS = (0, 1, 2, 3, 4)  # hours
MAIN = 2
DEMAND = 1.05


def _one(seed: int, batch: float, changeover: float) -> dict:
    scenario = common.clean(
        DEMAND, {"policy": {"lot_days": batch, "fixed_lots": True}, "production": {"changeover_hours": changeover}}
    )
    run = common.simulate(scenario, seed)
    hours = common.line_hours(run.events)
    return {line: (common.mean_late(run.events, common.products_of(line)), hours[line]["changing"]) for line in LINES}


def _karmarkar(line: str, changeover: float) -> float:
    """The batch of those tried with the shortest time through one queue: setup plus run over one less the load."""
    company = common.enterprise()
    data = next(li for li in company.lines if li.id == line)
    products = [p for p in company.products if p.line == line]
    yearly = {p.id: sum(c.demand.get(p.id, 0) for c in company.customers) for p in products}
    total = sum(yearly.values())
    unit = sum(yearly[p.id] * p.cycle_time for p in products) / total / common.SPEED / 3600  # hours a unit
    day = data.shifts * company.company.hours_per_shift
    rate = total * DEMAND / company.company.working_days_per_year / day  # units an hour
    best, chosen = float("inf"), BATCHES[-1]
    for batch in BATCHES:
        size = batch * day * data.oee / (unit * common.SPEED)
        setup = changeover if len(products) > 1 else 0
        load = rate / size * (setup + size * unit)
        if load < 1 and (time := (setup + size * unit) / (1 - load)) < best:
            best, chosen = time, batch
    return chosen


def t6(seeds: list[int]) -> Result:
    wanted = [(s, b, c) for c in CHANGEOVERS for b in BATCHES for s in seeds]
    results = dict(zip(wanted, common.run_all(_one, wanted), strict=True))

    def late(line, batch, changeover):
        return mean(results[s, batch, changeover][line][0] for s in seeds)

    def best(line, changeover):
        return min(BATCHES, key=lambda b: late(line, b, changeover))

    criteria = []
    for line in ("L2", "L3", "L4"):
        chosen = best(line, MAIN)
        inside = chosen not in (BATCHES[0], BATCHES[-1])
        values = [
            min(results[s, BATCHES[0], MAIN][line][0], results[s, BATCHES[-1], MAIN][line][0])
            - 1.25 * results[s, chosen, MAIN][line][0]
            if inside
            else -1.0
            for s in seeds
        ]
        criteria.append(Criterion(f"a: {line}, the best batch is inside the range and both ends 25% worse", values))
        order = [best(line, c) for c in (0, 1, 2, 4)]
        rising = all(x <= y for x, y in zip(order, order[1:], strict=False))
        criteria.append(
            Criterion(f"b: {line}, a longer changeover never moves the best batch down", [1.0 if rising else -1.0])
        )
    same = max(
        abs(results[s, b, c]["L1"][0] - results[s, b, 0]["L1"][0]) for s in seeds for b in BATCHES for c in CHANGEOVERS
    )
    criteria.append(Criterion("c: control, changeover time does not affect L1", [0.05 - same]))
    smallest = max(late(line, BATCHES[0], 0) - late(line, best(line, 0), 0) for line in ("L2", "L3", "L4"))
    criteria.append(Criterion("c: control, with no changeover the smallest batch is best", [0.05 - smallest]))
    differ = sum(best(line, MAIN) != _karmarkar(line, MAIN) for line in ("L2", "L3", "L4"))
    criteria.append(Criterion("value: the best batch differs from Karmarkar's on some line", [differ - 0.5]))
    for c in (1, 3):
        ends = [
            mean(
                min(results[s, BATCHES[0], c][line][0], results[s, BATCHES[-1], c][line][0])
                - min(results[s, b, c][line][0] for b in BATCHES[1:-1])
                for line in ("L2", "L3", "L4")
            )
            for s in seeds
        ]
        criteria.append(Criterion(f"robust, changeover {c} h: both ends worse than the middle", ends))
    rows = [
        [line, c, *(f"{late(line, b, c):.2f}" for b in BATCHES), best(line, c), _karmarkar(line, c)]
        for line in LINES
        for c in CHANGEOVERS
    ]
    header = ["Line", "Changeover, h", *(f"{b} d" for b in BATCHES), "Best", "Karmarkar"]
    hours = [[line, *(f"{mean(results[s, b, MAIN][line][1] for s in seeds):.0f}" for b in BATCHES)] for line in LINES]
    tables = [(header, rows), (["Changeover hours at 2 h", *(f"{b} d" for b in BATCHES)], hours)]
    return Result("T6", "Batch size", criteria, tables)
