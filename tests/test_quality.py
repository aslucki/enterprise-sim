from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from opslab.erp import book
from opslab.profile import load
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario

UNTIL = date(2026, 12, 11)


def run(name: str, seed: int = 1) -> list:
    return simulate(load(), UNTIL, seed, load_scenario(name), runs=None).events


@pytest.fixture(scope="module")
def with_actions():
    return run("baseline")


@pytest.fixture(scope="module")
def without_actions():
    return run("no-corrective-actions")


def scrapped(events: list) -> int:
    return sum(e.data["scrap"] for e in events if e.activity == "production finished")


def test_corrective_actions_remove_causes_and_so_less_is_scrapped(with_actions, without_actions):
    results = Counter(e.data["result"] for e in with_actions if e.activity == "corrective action closed")

    assert results["cause removed"] > 0
    assert not [e for e in without_actions if e.activity.startswith("corrective action")]
    # One run can be lucky either way, so the amounts are compared over a few.
    seeds = (2, 3, 4)
    helped = sum(scrapped(run("baseline", seed)) for seed in seeds)
    assert helped < 0.8 * sum(scrapped(run("no-corrective-actions", seed)) for seed in seeds)


def test_each_line_or_supplier_has_one_action_at_a_time_and_engineers_are_limited(with_actions):
    open_now: dict[str, str] = {}
    engineers = load_scenario("baseline").policy.quality_engineers
    for event in with_actions:
        if event.activity == "corrective action opened":
            assert event.data["target"] not in open_now.values()
            open_now[event.case] = event.data["target"]
            assert len(open_now) <= engineers
        elif event.activity == "corrective action closed":
            del open_now[event.case]


def test_a_calm_run_has_no_causes_to_find():
    assert not [e for e in run("calm") if e.activity.startswith("corrective action")]


def test_erpnext_knows_what_to_do_with_every_event_of_a_normal_year(with_actions):
    booker = Path(book.__file__).read_text()

    assert not {e.activity for e in with_actions if f'"{e.activity}"' not in booker}
