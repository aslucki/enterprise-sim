import json
import re

from opslab.factory import FACTORY, scene
from opslab.measure import figures, stored, summarise
from opslab.profile import load


def line():
    return next(line for line in load().lines if line.id == "L2")


def test_the_stored_scene_matches_the_definition():
    """After changing the line in enterprise/, run `uv run opslab build-line L2`."""
    folder = FACTORY / "l2"
    assert json.loads((folder / "scene.json").read_text()) == scene(line())


def test_every_signal_of_the_scene_is_declared_by_the_program():
    program = (FACTORY / "l2" / "plc" / "program.st").read_text()
    declared = set(re.findall(r"\b\w+\b", program))
    params = [part["params"] for part in scene(line())["parts"]]
    tags = {value for p in params for key, value in p.items() if key == "tag" or key.endswith("Tag")}
    assert tags and tags <= declared


def test_a_measurement_splits_the_time_by_state_and_counts_jams():
    traces = {f"State{n}": {"start": 0, "changes": []} for n in range(1, 6)}
    traces["State1"]["changes"] = [{"t": 10, "v": 1}, {"t": 30, "v": 4}, {"t": 40, "v": 1}, {"t": 50, "v": 2}]
    traces["Tested"] = {"start": 0, "changes": [{"t": 60, "v": 7}]}
    traces["Failed"] = {"start": 0, "changes": []}

    result = summarise(line(), traces, 100)

    assert (result.good, result.bad) == (7, 0)
    assert result.stations[0].shares == [0.1, 0.3, 0.5, 0, 0.1]
    assert result.stations[0].jams == 1


def test_the_stored_measurement_is_of_the_line_as_defined():
    """After changing station figures, run `uv run opslab measure L2 --save`."""
    measurement = json.loads((FACTORY / "l2" / "measurement.json").read_text())
    assert measurement["figures"] == figures(line())
    assert 0 < stored()["L2"] <= 1
