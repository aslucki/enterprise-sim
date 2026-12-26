"""T5: wrong stock records stop lines that seem to have parts."""

from datetime import date
from statistics import mean

from opslab.sim.calendar import is_working_day
from opslab.validation import common
from opslab.validation.common import LINES, Criterion, Result

LOSSES = (0, 0.01, 0.02, 0.05, 0.10)
MAIN = 0.10
BOOKING = (0.01, 0.02, 0.05)
COUNTS = (0, 63, 21)  # working days between counts: never, quarterly, monthly
SAFETY_DAYS = 10
LOOK_BACK = 70  # days: the longest lead time, within which a count's shortage is still being made up


def _one(seed: int, loss: float, booking: float, count: int, recorded: bool) -> dict:
    scenario = common.clean(
        1.0,
        {
            "stock": {"loss_rate": loss, "loss_recorded": recorded, "booking_errors": booking},
            "policy": {"part_safety_days": SAFETY_DAYS, "count_every_days": count},
        },
    )
    bom = {p.id: p.bom for p in common.enterprise().products}
    stopped = dict.fromkeys(LINES, False)
    result = {"stopped": 0, "shown": 0}
    episode_shown = dict.fromkeys(LINES, False)
    seen = [0]
    counted: dict[str, date] = {}  # part: when records that showed it were last found wrong

    def look(day, run):
        new = run.events[seen[0] :]
        seen[0] = len(run.events)
        if not is_working_day(day) or day < common.SINCE:
            return
        plant, company = run.sim.world.plant, run.sim.company
        for line in LINES:
            queued = company.queued(line)
            standing = bool(queued) and not any(
                all(plant.part_stock[p] >= n * w.qty - 1e-6 for p, n in bom[w.product].items()) for w in queued
            )
            if standing and not stopped[line]:
                episode_shown[line] = False
            if standing:
                missing = {
                    p for w in queued for p, n in bom[w.product].items() if plant.part_stock[p] < n * w.qty - 1e-6
                }
                episode_shown[line] |= any(
                    e.activity == "part missing" and e.actor == line and e.data["shown"] for e in new
                ) or any(p in counted and (day - counted[p]).days <= LOOK_BACK for p in missing)
                result["stopped"] += 1
                result["shown"] += episode_shown[line]
            stopped[line] = standing
        counted.update({e.data["part"]: day for e in new if e.activity == "part missing" and e.data["shown"]})

    run = common.daily(scenario, seed, look)
    first = next((e.time.date() for e in run.events if e.activity == "part missing" and e.data["shown"]), None)
    result["first"] = sum(is_working_day(d) for d in common.days(date(2026, 1, 1), first)) if first else None
    result["oem"] = common.measures(run.events)["on_time_oem"]
    return result


def t5(seeds: list[int]) -> Result:
    kinds = [(loss, 0.0, count, False) for loss in LOSSES for count in COUNTS]
    kinds += [(0.0, b, 0, False) for b in BOOKING]
    kinds += [(MAIN, 0.0, 0, True), (0.05, 0.0, 0, True), (0.15, 0.0, 0, True), (0.15, 0.0, 0, False),
              (0.15, 0.0, 21, False)]  # fmt: skip
    wanted = [(s, *k) for k in dict.fromkeys(kinds) for s in seeds]
    results = dict(zip(wanted, common.run_all(_one, wanted), strict=True))

    def at(s, loss, count=0, recorded=False, booking=0.0):
        return results[s, loss, booking, count, recorded]

    def added(s, loss, count=0, recorded=False, booking=0.0):
        return at(s, loss, count, recorded, booking)["stopped"] - at(s, 0)["stopped"]

    def onset(s, loss):
        calculated, first = SAFETY_DAYS / loss, at(s, loss)["first"]
        return 0.25 - abs(first - calculated) / calculated if first else -1.0

    def shown(s, loss):
        extra = added(s, loss)
        return (at(s, loss)["shown"] - at(s, 0)["shown"]) / extra - 0.7 if extra > 0 else -0.7

    def removed(s, loss):
        extra = added(s, loss)
        return 1 - added(s, loss, 21) / extra - 0.7 if extra > 0 else -0.7

    def control(s, loss):
        extra = added(s, loss)
        return 0.2 - added(s, loss, recorded=True) / extra if extra > 0 else -0.8

    checks = [
        ("a: at 5% loss shortages start within 25% of safety days over loss rate", lambda s: onset(s, 0.05)),
        ("a: the same at 10% loss", lambda s: onset(s, 0.10)),
        ("a: at 1% loss no shortage within the year", lambda s: 0.5 - (at(s, 0.01)["first"] is not None)),
        ("b: 70% of the added standing is for parts the records show", lambda s: shown(s, MAIN)),
        ("c: monthly counting removes 70% of it", lambda s: removed(s, MAIN)),
        ("d: control, the same losses recorded at once do at most 20% of the harm", lambda s: control(s, MAIN)),
    ]
    for loss in (0.05, 0.15):
        checks += [
            (f"robust, loss {loss:.0%}: it adds standing", lambda s, x=loss: float(added(s, x))),
            (f"robust, loss {loss:.0%}: counting helps", lambda s, x=loss: float(added(s, x) - added(s, x, 21))),
        ]
    criteria = [Criterion(name, [value(s) for s in seeds]) for name, value in checks]
    rows = [
        [f"{loss:.0%} lost", {0: "never", 63: "quarterly", 21: "monthly"}[count],
         f"{mean(at(s, loss, count)['stopped'] for s in seeds):.0f}",
         f"{mean(at(s, loss, count)['shown'] for s in seeds):.0f}",
         f"{mean(at(s, loss, count)['oem'] for s in seeds):.0%}"]
        for loss in LOSSES for count in COUNTS
    ]  # fmt: skip
    rows += [
        [f"{b:.0%} of receipts booked wrong", "never",
         f"{mean(at(s, 0.0, booking=b)['stopped'] for s in seeds):.0f}",
         f"{mean(at(s, 0.0, booking=b)['shown'] for s in seeds):.0f}",
         f"{mean(at(s, 0.0, booking=b)['oem'] for s in seeds):.0%}"]
        for b in BOOKING
    ]  # fmt: skip
    rows.append([
        f"{MAIN:.0%} lost and recorded", "never", f"{mean(at(s, MAIN, recorded=True)['stopped'] for s in seeds):.0f}",
        "-", f"{mean(at(s, MAIN, recorded=True)['oem'] for s in seeds):.0%}",
    ])  # fmt: skip
    header = ["Records", "Counted", "Line-days standing for parts", "of them shown in stock", "OEM on time"]
    return Result("T5", "Wrong stock records", criteria, [(header, rows)])
