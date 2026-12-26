"""Run the validation tests and write what they found to docs/validation-results.md."""

from pathlib import Path

from opslab.validation import batches, checks, defects, disruption, growth, load, records
from opslab.validation.common import Result, with_more_seeds

PATH = Path(__file__).resolve().parents[3] / "docs" / "validation-results.md"
TESTS = {
    "K1": checks.k1,
    "K2": checks.k2,
    "T1": load.t1,
    "T2": disruption.t2,
    "T3": defects.t3,
    "T4": growth.t4,
    "T5": records.t5,
    "T6": batches.t6,
}


def _table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return [*out, *("| " + " | ".join(str(x) for x in row) + " |" for row in rows), ""]


def section(result: Result) -> list[str]:
    out = [f"## {result.test}. {result.title}: {result.verdict}", "", f"Seeds {result.seeds}.", ""]
    rows = []
    for c in result.criteria:
        middle, low, high = c.interval()
        spread = f"{middle:.3g}" if len(c.values) < 2 else f"{middle:.3g} ({low:.3g} to {high:.3g})"
        rows.append([c.name, spread, c.verdict])
    out += _table(["Criterion (met when the margin is above 0)", "Margin, 95% interval", "Verdict"], rows)
    for header, table in result.tables:
        out += _table(header, table)
    return out + [*result.remarks, *([""] if result.remarks else [])]


def write(names: list[str], log=print) -> list[Result]:
    results = []
    for name in names:
        results.append(with_more_seeds(TESTS[name]))
        log(f"{name}: {results[-1].verdict}")
    if list(names) == list(TESTS):
        out = [
            "# Validation results",
            "",
            "Written by `uv run opslab validate`. What was tested and what it means: [validation.md](validation.md).",
            "",
        ]
        out += _table(["Test", "Verdict"], [[f"{r.test}. {r.title}", r.verdict] for r in results])
        for result in results:
            out += section(result)
        PATH.write_text("\n".join(out))
    else:
        for result in results:
            print("\n".join(section(result)))
    return results
