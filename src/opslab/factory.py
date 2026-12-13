"""Write the 3D scene of a line for Open Industry Project from the enterprise definition.

The control program is written by hand (factory/<line>/plc/program.st) and is not touched.
"""

import json
import math
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from opslab.profile import Enterprise, Line

REPOSITORY = Path(__file__).resolve().parents[2]
FACTORY = REPOSITORY / "factory"
# Open Industry Project is expected next to this repository.
SIMULATOR = Path(os.environ.get("OPSLAB_OIP") or REPOSITORY.parent / "open-industry-project")
COPIES = REPOSITORY / "data" / "line"

# Metres. The belt runs along +x from the feed to the good-parts end.
DECK = 0.8
WIDTH = 0.5
SPEED = 0.5  # m/s
FIRST_STOP = 1.5
PITCH = 1.2
UNIT_LENGTH = 0.25  # of the carrier in parts/hds.gear-motor
# What each station does, in order: the tool its machine carries. The last one is the tester, which has no portal of
# its own: it stands under the reader.
TOOLS = ("winder", "press", "gears", "housing", "none")
PARTS = ("hds.gear-motor", "hds.station")
SENSOR_BEFORE_STOP = 0.12
REJECT_AFTER_TESTER = 1.0
PUSHER_FACE = 1.103  # from the diverter's origin to its blade, which pushes along its local -z
END_AFTER_REJECT = 1.4
# The tester reads a good or a bad unit off the unit itself: this is the simulated measurement.
GOOD, BAD = 1, 2
BAD_IN_HUNDRED = 3  # far more than the line's real scrap rate, so that rejects show up in a short run


def _part(id: str, kind: str, name: str, x: float, y: float, z: float, turn: float = 0, **params) -> dict:
    return {
        "id": id,
        "type": "part",
        "packageId": kind if "." in kind else f"oip.{kind}",
        "name": name,
        "position": [round(x, 3), round(y, 3), round(z, 3)],
        "rotationY": turn,
        "params": params,
    }


def _eye(id: str, name: str, x: float, tag: str) -> dict:
    return _part(id, "diffuse-sensor", name, x, DECK - 0.02, -(WIDTH / 2 + 0.06), maxRange=WIDTH + 0.1,
                 tag=tag)  # fmt: skip


def scene(line: Line, seed: int = 0, steady: bool = False) -> dict:
    """The same seed gives the same process times and jams; `steady` switches both kinds of variation off."""
    stops = [FIRST_STOP + PITCH * i for i in range(len(line.stations))]
    reject = stops[-1] + REJECT_AFTER_TESTER
    end = reject + END_AFTER_REJECT
    values = ",".join([str(GOOD)] * (100 - BAD_IN_HUNDRED) + [str(BAD)] * BAD_IN_HUNDRED)
    parts = [
        _part("belt", "belt-conveyor", "Belt", 0, DECK, 0, segments=[[round(end, 3), 0]], width=WIDTH,
              standHeight=DECK, fpmUnits=False, speed=SPEED, guardHeight=0.06,
              guardOpenings=[[reject - 0.45, reject + 0.45, 0]]),
        _part("feed", "box-spawner", "Feed", 0.35, DECK + 0.45, 0, release="enable", boxesPerMinute=1,
              mixAttribute="code", mixValues=values, randomColors=True, product="hds.gear-motor",
              runTag="Feed", countTag="Fed"),
    ]  # fmt: skip
    for number, (station, x) in enumerate(zip(line.stations, stops, strict=True), 1):
        parts.append(
            _part(
                f"stop{number}",
                "blade-stop",
                f"{station.name} stop",
                x,
                DECK,
                0,
                width=WIDTH,
                active=True,
                tag=f"Stop{number}",
            )  # fmt: skip
        )
        parts.append(
            _part(
                f"machine{number}",
                "hds.station",
                f"{station.name} machine",
                x - UNIT_LENGTH / 2,
                0,
                0,
                tool=TOOLS[number - 1],
                frame="no" if TOOLS[number - 1] == "none" else "yes",
                startTag=f"Start{number}",
                doneTag=f"Done{number}",
                jamTag=f"Jam{number}",
                seconds=station.process_seconds,
                spread=0 if steady else station.process_spread,
                jamShare=0 if steady else station.jam_share,
                jamSeconds=station.jam_seconds,
                seed=seed * 100 + number,
            )  # fmt: skip
        )
        parts.append(_eye(f"eye{number}", f"{station.name} sensor", x - SENSOR_BEFORE_STOP, f"Eye{number}"))
        parts.append(
            _part(
                f"light{number}",
                "stack-light",
                station.name,
                x,
                DECK,
                WIDTH / 2 + 0.2,
                tag=f"Light{number}",
            )  # fmt: skip
        )
    parts += [
        _part("reader", "barcode-scanner", "Test result", stops[-1] - UNIT_LENGTH / 2, 0, 0, width=WIDTH + 0.4,
              surfaceHeight=DECK, codeTag="Result"),
        _eye("eyeReject", "Reject sensor", reject - 0.4, "EyeReject"),
        _part("pusher", "diverter", "Reject pusher", reject, DECK - 0.2, -(WIDTH / 2 + 0.02 + PUSHER_FACE),
              turn=round(math.pi, 6),
              divertDistance=0.6, standHeight=DECK - 0.2, tag="Push"),
        _part("rejects", "despawner", "Reject bin", reject, 0, 1.0, length=1.6, width=1.4, height=0.6,
              countTag="Rejected"),
        _part("good", "despawner", "Good units", end + 0.3, 0, 0, length=0.8, width=1.0, height=1.2,
              countTag="Good"),
    ]  # fmt: skip
    return {"version": 4, "parts": parts}


def line_in_3d(enterprise: Enterprise, line_id: str) -> Line:
    line = next((line for line in enterprise.lines if line.id == line_id), None)
    if line is None or any(s.process_seconds is None for s in line.stations):
        raise ValueError(f"line {line_id!r} has no process_seconds for its stations in production.yaml")
    return line


def build(enterprise: Enterprise, line_id: str, folder: Path = FACTORY) -> Path:
    line = line_in_3d(enterprise, line_id)
    target = folder / line_id.lower()
    target.mkdir(parents=True, exist_ok=True)
    tests = sorted(f"tests/{p.name}" for p in (target / "tests").glob("*.test.json"))
    project = {
        "version": 7,
        "name": f"{line.id} {line.name}",
        "packages": [f"parts/{part}" for part in PARTS],
        "scene": "scene.json",
        "program": ["plc/program.st"],
        "tests": tests,
    }
    (target / "project.json").write_text(json.dumps(project, indent=2) + "\n")
    (target / "scene.json").write_text(json.dumps(scene(line), indent=2) + "\n")
    return target


def launch(line_id: str, simulator: Path = SIMULATOR) -> subprocess.Popen:
    """Open a line in the desktop simulator.

    The application gets a fresh copy: it keeps the folder it opens in step with the editor, rewrites its files, and
    at the commit we use cannot reopen what it wrote.
    """
    source = FACTORY / line_id.lower()
    desktop = simulator / "apps" / "desktop"
    electron = desktop / "node_modules" / "electron" / "dist" / "electron"
    if not (source / "project.json").exists():
        raise RuntimeError(f"there is no 3D line {line_id!r} in {FACTORY}")
    if not electron.exists():
        raise RuntimeError(f"no desktop simulator in {simulator}: see docs/factory.md")
    if not (simulator / "dist" / "app" / "index.html").exists():
        print("building the simulator, once; this takes a few minutes")
        subprocess.run(["npm", "run", "build"], cwd=simulator, check=True)
    copy = COPIES / f"{line_id.lower()}-{datetime.now():%Y%m%d-%H%M%S}"
    shutil.copytree(source, copy)
    log = (COPIES / "app.log").open("w")
    env = os.environ | {"OIP_DESKTOP_PROD": "1"}
    command = [electron, "-r", FACTORY / "dark.cjs", desktop, copy]
    return subprocess.Popen(command, cwd=desktop, env=env, stdout=log, stderr=log)
