"""What an automatic order reader must achieve to beat the sales clerk, and which of its faults cost money.

A reader is only figures here: it enters orders at once, types a share of them wrongly and misses a share. No
program or model reads anything. Run with `uv run python -m opslab.validation.order_entry`.
"""

from statistics import mean

from opslab.sim.scenario import load_scenario
from opslab.validation.common import Criterion, change, measures, run_all, simulate

SEEDS = range(401, 461)
RATES = (0, 0.01, 0.02, 0.05, 0.1, 0.2)
MISSED = (0.02, 0.05, 0.1)
KINDS = ("quantity", "date", "price", "product", "duplicate")
NOTICED = (0.35, 1.0)  # beside the usual 0.7
SHOWN = ("penalties", "on_time_oem", "on_time_own", "profit_after_holding")


def reader(wrong: float = 0, missed: float = 0, kind: str | None = None) -> dict:
    return {
        "order_mistyped": wrong,
        "order_late": 0,
        "order_overlooked": missed,
        "order_mistake_kinds": (kind,) if kind else (),
    }


ARMS = {
    "clerk today": {},
    **{f"reader {r:.0%} wrong": reader(r) for r in RATES},
    **{f"reader missing {m:.0%}": reader(missed=m) for m in MISSED},
    **{f"5% wrong, {k} only": reader(0.05, kind=k) for k in KINDS},
}


def _one(seed: int, arm: str, noticed: float | None) -> dict:
    sections = {"policy": ARMS[arm]}
    if noticed is not None:
        sections["sales"] = {"order_error_noticed": noticed}
    run = simulate(change(load_scenario("baseline"), sections), seed)
    return {key: measures(run.events)[key] for key in SHOWN}


def main() -> None:
    clerk, best, worst = "clerk today", "reader 0% wrong", "reader 20% wrong"
    wanted = [(s, a, None) for a in ARMS for s in SEEDS]
    wanted += [(s, a, n) for n in NOTICED for a in (clerk, best, worst) for s in SEEDS]
    results = dict(zip(wanted, run_all(_one, wanted), strict=True))

    def against(arm, other, key="penalties", noticed=None):
        return [results[s, arm, noticed][key] - results[s, other, noticed][key] for s in SEEDS]

    criteria = [
        Criterion("C1: a faultless reader pays fewer penalties than the clerk", against(clerk, best)),
        Criterion("C2: 20% wrong costs more than faultless", against(worst, best)),
        Criterion("C3: 20% wrong costs more than the clerk", against(worst, clerk)),
    ]
    for n in NOTICED:
        criteria.append(Criterion(f"robust C1, noticed {n:.0%}", against(clerk, best, noticed=n)))
        criteria.append(Criterion(f"robust C3, noticed {n:.0%}", against(worst, clerk, noticed=n)))
    for c in criteria:
        middle, low, high = c.interval()
        print(f"{c.verdict:12} {middle:>10,.0f} ({low:,.0f} to {high:,.0f})  {c.name}")
    print(f"\n| Arm | {' | '.join(SHOWN)} | penalties against the clerk | profit against the clerk |")
    for arm in ARMS:
        cells = [f"{mean(results[s, arm, None][k] for s in SEEDS):,.3f}" for k in SHOWN]
        for key in ("penalties", "profit_after_holding"):
            middle, low, high = Criterion("", against(arm, clerk, key)).interval()
            cells.append(f"{middle:+,.0f} ({low:+,.0f} to {high:+,.0f})")
        print(f"| {arm} | {' | '.join(cells)} |")


if __name__ == "__main__":
    main()
