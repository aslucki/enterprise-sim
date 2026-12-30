"""Run a line's 3D simulation without graphics for a long stretch and count what it produced and lost."""

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from opslab import factory
from opslab.profile import Line

WAITING, WORKING, BLOCKED, FAULTY, JAMMED = range(5)


@dataclass(frozen=True)
class Station:
    name: str
    shares: list[float]  # of the measured time, by state
    jams: int


@dataclass(frozen=True)
class Measurement:
    hours: float
    good: int
    bad: int
    stations: list[Station]


def measure(line: Line, hours: float, seed: int, steady: bool, simulator: Path = factory.SIMULATOR) -> Measurement:
    source = factory.FACTORY / line.id.lower()
    copy = factory.COPIES / f"measure-{datetime.now():%Y%m%d-%H%M%S-%f}-{'steady' if steady else seed}"
    shutil.copytree(source, copy)
    (copy / "scene.json").write_text(json.dumps(factory.scene(line, seed, steady)))
    duration = round(hours * 3600)
    test = {"name": "Measurement", "duration": duration, "checks": [{"eventually": True, "tag": "Tested", "min": 1}]}
    (copy / "tests" / "measure.test.json").write_text(json.dumps(test))
    project = json.loads((copy / "project.json").read_text())
    project["tests"] = ["tests/measure.test.json"]
    (copy / "project.json").write_text(json.dumps(project))
    states = [f"State{n}" for n in range(1, len(line.stations) + 1)]
    command = ["npm", "run", "-s", "test-project", "--", str(copy), "--only", "measure.test.json"]
    command += ["--trace", ",".join([*states, "Tested", "Failed"]), "--json"]
    # Into a file: the runner exits without flushing a pipe, which cuts a long trace short.
    output = copy / "result.json"
    try:
        with output.open("w") as file:
            done = subprocess.run(command, cwd=simulator, stdout=file, stderr=subprocess.PIPE, text=True)
        result = json.loads(output.read_text())["tests"][0]
        traces = {trace["tag"]: trace for trace in result["trace"]}
    except (ValueError, KeyError, IndexError):
        raise RuntimeError(f"the simulator did not finish the run:\n{done.stderr[-2000:]}") from None
    finally:
        shutil.rmtree(copy)
    return summarise(line, traces, duration)


def summarise(line: Line, traces: dict[str, dict], duration: float) -> Measurement:
    stations = []
    for number, station in enumerate(line.stations, 1):
        trace = traces[f"State{number}"]
        seconds = [0.0] * 5
        state, since, jams = int(trace["start"]), 0.0, 0
        for change in trace["changes"]:
            seconds[state] += change["t"] - since
            state, since = int(change["v"]), change["t"]
            jams += state == JAMMED
        seconds[state] += duration - since
        stations.append(Station(station.name, [s / duration for s in seconds], jams))

    def final(tag: str) -> int:
        changes = traces[tag]["changes"]
        return int(changes[-1]["v"] if changes else traces[tag]["start"])

    return Measurement(duration / 3600, final("Tested") - final("Failed"), final("Failed"), stations)


def compare(line: Line, hours: float, seed: int) -> tuple[Measurement, Measurement]:
    """The line with its variation, and the same line without any: what the difference costs."""
    with ThreadPoolExecutor() as pool:
        varied, steady = (pool.submit(measure, line, hours, seed, flag) for flag in (False, True))
        return varied.result(), steady.result()


def performance(varied: Measurement, steady: Measurement) -> float:
    """The share of its steady output that the line still makes with uneven times and jams."""
    return (varied.good + varied.bad) / (steady.good + steady.bad)


def figures(line: Line) -> list[list[float]]:
    """What a measurement depends on in production.yaml, to notice when it is out of date."""
    return [[s.process_seconds, s.process_spread, s.jam_share, s.jam_seconds] for s in line.stations]


def save(line: Line, varied: Measurement, steady: Measurement, seed: int, folder: Path = factory.FACTORY) -> Path:
    path = folder / line.id.lower() / "measurement.json"
    result = {"line": line.id, "performance": round(performance(varied, steady), 4), "hours": varied.hours}
    path.write_text(json.dumps(result | {"seed": seed, "figures": figures(line)}) + "\n")
    return path


def stored(folder: Path = factory.FACTORY) -> dict[str, float]:
    """Measured performance by line id, for the lines that have been measured."""
    results = [json.loads(path.read_text()) for path in sorted(folder.glob("*/measurement.json"))]
    return {result["line"]: result["performance"] for result in results}


def report(varied: Measurement, steady: Measurement) -> str:
    units, ideal = varied.good + varied.bad, steady.good + steady.bad
    out = [
        f"{varied.hours:g} simulated hours",
        "",
        f"{'':28}{'with variation':>16}{'without':>10}",
        f"{'units tested':28}{units:>16,}{ideal:>10,}",
        f"{'good':28}{varied.good:>16,}{steady.good:>10,}",
        f"{'bad':28}{varied.bad:>16,}{steady.bad:>10,}",
        f"{'units per hour':28}{units / varied.hours:>16.1f}{ideal / steady.hours:>10.1f}",
        "",
        f"Lost to uneven times and jams: {1 - performance(varied, steady):.1%} of output",
        "",
        f"{'Station, share of the time':28}{'working':>9}{'blocked':>9}{'waiting':>9}{'jammed':>8}{'jams':>6}",
    ]
    for s in varied.stations:
        shares = [s.shares[WORKING], s.shares[BLOCKED], s.shares[WAITING]]
        out.append(f"{s.name:28}{''.join(f'{v:9.1%}' for v in shares)}{s.shares[JAMMED]:8.1%}{s.jams:6}")
    return "\n".join(out)
