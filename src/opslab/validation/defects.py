"""T3: stock hides defects, because what is made from a bad station sits before anyone complains."""

from datetime import date
from statistics import mean

from opslab.validation import common
from opslab.validation.common import LINES, SINCE, Criterion, Result

STOCK = (0.5, 1, 2, 3)  # times the usual finished safety stock
USUAL = {"oem": 6, "b2b": 0, "own": 15}
CAUSES = 2.0  # per line and year
CAUSE_DAYS = 90  # how long a cause lasts on average if nobody finds it
# Goods made up to MADE_TO are followed until their complaints are in.
MADE_TO, FOLLOWED_TO = date(2026, 9, 30), date(2026, 12, 30)


def _one(seed: int, stock: float, latent: float, causes: float) -> dict:
    sections = {
        "quality": {
            "line_problems": causes,
            "line_problem_scrap": (0.02, 0.06),
            "problem_days": (30, 150),
            "latent_share": latent,
        },  # fmt: skip
        "policy": {"finished_safety_days": {k: v * stock for k, v in USUAL.items()}},
        "penalties": {"claim": {"oem": 1500, "b2b": 400, "own": 100}},
    }
    sold: list[float] = []

    def look(day, run):
        if SINCE <= day <= MADE_TO:
            sold.append(sum(run.sim.world.plant.finished.values()))

    run = common.daily(common.clean(1.0, sections), seed, look, until=FOLLOWED_TO)
    made, shipped, delays, bad, ages = {}, 0, [], 0, []
    for e in run.events:
        day = e.time.date()
        if e.activity == "production finished":
            made[e.case] = day
        elif e.activity == "goods shipped" and SINCE <= day <= MADE_TO:
            shipped += e.data["qty"]
            ages += [((day - made[lot]).days, qty) for lot, qty in e.data["lots"] if lot in made]
        elif e.activity == "complaint received":
            origin = made.get(e.data["work_orders"][0])
            if origin and SINCE <= origin <= MADE_TO:
                bad += e.data["defective"]
                delays.append((day - origin).days)
    plant = run.sim.world.plant
    active = sum(p.since.date() <= MADE_TO and p.until.date() >= SINCE for line in LINES for p in plant.problems[line])
    removed = sum(p.removed for line in LINES for p in plant.problems[line])
    return {
        "days_of_stock": mean(sold) / (shipped / len(common.days(SINCE, MADE_TO))),
        "to_complaint": mean(delays) if delays else None,
        "bad_per_cause": bad / max(1, active),
        "age": sum(a * q for a, q in ages) / sum(q for _, q in ages),
        "removed_share": removed / max(1, active),
        "removed": removed,
        "profit": common.measures(run.events)["profit_after_holding"],
    }


def _slope(points: list[tuple[float, float]]) -> float:
    x, y = mean(a for a, _ in points), mean(b for _, b in points)
    return sum((a - x) * (b - y) for a, b in points) / sum((a - x) ** 2 for a, _ in points)


def t3(seeds: list[int]) -> Result:
    kinds = [(1.0, CAUSES), (0.0, CAUSES), (1.0, CAUSES * 0.5), (1.0, CAUSES * 1.5)]
    wanted = [(s, k, latent, causes) for latent, causes in kinds for k in STOCK for s in seeds]
    results = dict(zip(wanted, common.run_all(_one, wanted), strict=True))

    def at(s, k, latent=1.0, causes=CAUSES):
        return results[s, k, latent, causes]

    def slope(s):
        points = [(at(s, k)["age"], at(s, k)["to_complaint"]) for k in STOCK]
        return _slope([(a, b) for a, b in points if b is not None])

    def measurable(s, causes=CAUSES):
        """Some seeds draw no cause that is active in the months measured: there is nothing to see in them."""
        return all(at(s, k, causes=causes)["to_complaint"] is not None for k in STOCK)

    def ratio(s, latent=1.0, causes=CAUSES):
        return at(s, 3, latent, causes)["bad_per_cause"] / max(1.0, at(s, 1, latent, causes)["bad_per_cause"])

    def size(s):
        extra = at(s, 3)["to_complaint"] - at(s, 1)["to_complaint"]
        predicted = at(s, 1)["removed_share"] * extra / CAUSE_DAYS
        return 0.5 * predicted - abs(ratio(s) - 1 - predicted)

    checks = [
        ("a: a day more of age at shipment adds 0.8 to 1.2 days to the complaint", lambda s: 0.2 - abs(slope(s) - 1)),
        ("b: three times the stock, more bad units delivered per cause", lambda s: ratio(s) - 1),
        ("b: by as much as removed causes living longer would give, within half", size),
        ("c: control, causes the end test sees show no such rise", lambda s: 1.2 - ratio(s, 0.0)),
    ]
    criteria = [Criterion(name, [value(s) for s in seeds if measurable(s)]) for name, value in checks]
    for f in (0.5, 1.5):
        more = [ratio(s, 1.0, CAUSES * f) - 1 for s in seeds if measurable(s, CAUSES * f)]
        criteria.append(Criterion(f"robust, causes x{f}: more stock, more bad units", more))
    used = [s for s in seeds if measurable(s)]
    rows = [
        [f"x{k}", f"{mean(at(s, k)['days_of_stock'] for s in used):.1f}",
         f"{mean(at(s, k)['to_complaint'] or 0 for s in used):.1f}",
         f"{mean(at(s, k)['bad_per_cause'] for s in used):,.0f}",
         f"{mean(at(s, k)['removed'] for s in used):.1f}",
         f"{mean(at(s, k)['profit'] for s in used) / 1e3:,.0f}",
         f"{mean(at(s, k, 0.0)['profit'] for s in used) / 1e3:,.0f}"]
        for k in STOCK
    ]  # fmt: skip
    header = ["Finished stock", "Days of stock", "Days to complaint", "Bad units per cause", "Causes removed",
              "Profit after holding, EUR k (hidden)", "(seen by the end test)"]  # fmt: skip
    remarks = (f"Left out, no cause active in the months measured: {len(seeds) - len(used)} of {len(seeds)} seeds.",)
    return Result("T3", "Stock hides defects", criteria, [(header, rows)], remarks=remarks)
