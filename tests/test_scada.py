from pathlib import Path

from opslab import factory, scada
from opslab.profile import load

PROGRAM = (Path(__file__).resolve().parents[1] / "factory" / "l2" / "plc" / "program.st").read_text()


def test_the_screen_and_alarms_refer_only_to_variables_of_the_plc_and_cover_every_station():
    line = factory.line_in_3d(load(), "L2")

    project = scada.project(line)

    tags = project["devices"][scada.DEVICE]["tags"]
    view = project["hmi"]["views"][0]
    used = {item["property"]["variableId"] for item in view["items"].values()}
    used |= {alarm["property"]["variableId"] for alarm in project["alarms"]}
    assert used == set(tags)
    for name in tags:
        assert name.split(".")[1] in PROGRAM  # Main.S1.Cycles: the station block S1
    assert len(project["alarms"]) == 2 * len(line.stations)
    for key in view["items"]:
        assert f'id="{key}"' in view["svgcontent"]
    for station in line.stations:
        assert station.name in view["svgcontent"]
