import json
import re

from opslab.factory import FACTORY, config, scene
from opslab.profile import load


def line():
    return next(line for line in load().lines if line.id == "L2")


def test_the_stored_scene_matches_the_definition():
    """After changing the line in enterprise/, run `uv run opslab build-line L2`."""
    folder = FACTORY / "l2"
    assert json.loads((folder / "scene.json").read_text()) == scene(line())
    assert (folder / "plc" / "config.st").read_text() == config(line())


def test_every_signal_of_the_scene_is_declared_by_the_program():
    program = (FACTORY / "l2" / "plc" / "program.st").read_text()
    declared = set(re.findall(r"\b\w+\b", program))
    params = [part["params"] for part in scene(line())["parts"]]
    tags = {value for p in params for key, value in p.items() if key == "tag" or key.endswith("Tag")}
    assert tags and tags <= declared
