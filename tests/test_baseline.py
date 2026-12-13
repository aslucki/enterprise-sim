"""The written baseline."""

from opslab import baseline
from opslab.profile import load
from opslab.sim.scenario import load_scenario


def test_every_scenario_it_compares_exists_and_says_what_it_is():
    names = [n for pair in baseline.DECISIONS for n in pair] + baseline.CONDITIONS
    assert all(load_scenario(name) for name in names)
    assert all(baseline.described(n) for n, _ in baseline.DECISIONS) and all(
        map(baseline.described, baseline.CONDITIONS)
    )


def test_the_report_compares_each_choice_run_by_run():
    text = baseline.report(load(), range(1, 3))
    assert "## What a decision changes" in text
    assert all(f"`{name}`" in text for name, _ in baseline.DECISIONS)
