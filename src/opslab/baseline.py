"""The written baseline: how the company does as it is run today, and what other choices would change."""

from datetime import date
from math import isnan

from opslab.profile import Enterprise
from opslab.sim.measures import ROWS, SCALE, measure
from opslab.sim.run import simulate
from opslab.sim.scenario import SCENARIOS, load_scenario

SINCE, UNTIL = date(2026, 3, 1), date(2026, 11, 30)  # whole months, after the start-up weeks
PATH = SCENARIOS.parent / "docs" / "baseline.md"

# (scenario, the one it is compared with). Each says what it changes in the first lines of its file.
DECISIONS = [
    ("average-planning", "baseline"),
    ("express", "baseline"),
    ("quote-higher", "baseline"),
    ("hold-prices", "baseline"),
    ("no-overtime", "baseline"),
    ("extra-operators", "baseline"),
    ("no-corrective-actions", "baseline"),
    ("motor-crisis-no-reaction", "motor-crisis"),
    ("motor-crisis-buffered", "motor-crisis"),
    ("careless-buyer", "baseline"),
    ("motor-crisis-unread", "motor-crisis"),
]
CONDITIONS = ["calm", "motor-crisis", "labour-shortage", "tight-cash", "l2-no-jams"]

# What a decision is judged by: (measure, column, format of a difference, whether more is better).
JUDGED = [
    ("profit", "Profit, EUR k", 1e-3, "{:+,.0f}", True),
    ("profit_after_holding", "After holding cost, EUR k", 1e-3, "{:+,.0f}", True),
    ("on_time_oem", "OEM on time, points", 100, "{:+.1f}", True),
    ("on_time_own", "Own on time, points", 100, "{:+.1f}", True),
    ("stock", "Stock, EUR k", 1e-3, "{:+,.0f}", False),
    ("cash", "Cash, EUR k", 1e-3, "{:+,.0f}", True),
]


def described(name: str) -> str:
    """The comment at the top of a scenario file."""
    lines = []
    for line in (SCENARIOS / f"{name}.yaml").read_text().splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.lstrip("# "))
    return " ".join(lines)


def runs(enterprise: Enterprise, names: list[str], seeds: range, log=lambda _: None) -> dict[str, list[dict]]:
    """The measures of each scenario, one set for each seed."""
    results = {}
    for name in names:
        log(name)
        scenario = load_scenario(name)
        results[name] = [
            measure(enterprise, simulate(enterprise, UNTIL, seed, scenario, runs=None).events, UNTIL, SINCE)
            for seed in seeds
        ]
    return results


def _cell(key: str, style: str, value: float) -> str:
    return "-" if isnan(value) else style.format(value * SCALE.get(key, 1))


def _average(results: list[dict], key: str) -> float:
    return sum(r[key] for r in results) / len(results)


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = [f"| {' | '.join(header)} |", "|---|" + "--:|" * (len(header) - 1)]
    return out + [f"| {' | '.join(row)} |" for row in rows]


def report(enterprise: Enterprise, seeds: range, log=lambda _: None) -> str:
    names = ["baseline", *CONDITIONS, *(name for name, _ in DECISIONS)]
    results = runs(enterprise, list(dict.fromkeys(names)), seeds, log)
    base = results["baseline"]

    out = [
        "# Baseline",
        "",
        "Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the",
        f"company. Every figure comes from {len(seeds)} simulated runs of {SINCE:%-d %B} to {UNTIL:%-d %B %Y},",
        "without ERPNext. The first two months are left out as start-up. All company data is invented.",
        "",
        "## The company as it is run today",
        "",
        "The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.",
        "",
    ]
    rows = [
        [label]
        + [
            _cell(key, style, v) for v in (_average(base, key), min(r[key] for r in base), max(r[key] for r in base))
        ]  # fmt: skip
        for key, label, style in ROWS
    ]
    out += _table(["Measure", "Average", "Lowest", "Highest"], rows)

    out += [
        "",
        "## What a decision changes",
        "",
        "Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns",
        "and absences. A figure is the average difference; in brackets, the runs in which it came out better.",
        "A difference that helps in only about half of the runs is not distinguishable from luck.",
        "",
    ]
    rows = []
    for name, reference in DECISIONS:
        row = [f"`{name}`" + (f" against `{reference}`" if reference != "baseline" else "")]
        for key, _, scale, style, more_is_better in JUDGED:
            differences = [(a[key] - b[key]) * scale for a, b in zip(results[name], results[reference], strict=True)]
            better = sum((d > 0) == more_is_better for d in differences if d)
            row.append(f"{style.format(sum(differences) / len(differences))} ({better})")
        rows.append(row)
    out += _table(["Choice", *(title for _, title, *_ in JUDGED)], rows)
    out += [""] + [f"- `{name}`: {described(name)}" for name, _ in DECISIONS]

    out += ["", "## Other circumstances", "", "Averages of the main measures when the world is different.", ""]
    shown = ["on_time_oem", "on_time_own", "revenue", "profit", "lowest_cash", "scrapped", "waiting_hours"]
    columns = ["baseline", *CONDITIONS]
    rows = [
        [label] + [_cell(key, style, _average(results[name], key)) for name in columns]
        for key, label, style in ROWS
        if key in shown
    ]
    out += _table(["Measure", *(f"`{name}`" for name in columns)], rows)
    out += [""] + [f"- `{name}`: {described(name)}" for name in CONDITIONS]

    out += [
        "",
        "## Judging a new way of deciding",
        "",
        "Run it under the same seeds as the baseline and report the difference and the number of runs it won, as",
        "above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running",
        "cash down, has to show it.",
        "",
    ]
    return "\n".join(out)
