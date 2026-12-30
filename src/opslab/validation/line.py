"""Is the line simulation good for anything? Which station of the 3D line is worth improving, against a calculation
on paper, what that is worth to the company, and how often the lines should be serviced.

Run with `uv run python -m opslab.validation.line stations` (about an hour) or `company NAME=GAIN ...` or `service`.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from opslab import factory, measure
from opslab.sim.scenario import load_scenario
from opslab.validation.common import Criterion, change, enterprise, measures, run_all, simulate

LINE = "L2"
HOURS, LINE_SEEDS = 8, range(1, 11)
SEEDS = range(601, 631)
RESULTS = Path(__file__).resolve().parents[3] / "data" / "validation" / "line-stations.json"
SHOWN = ("on_time_oem", "on_time_own", "penalties", "profit_after_holding", "breakdown_hours", "maintenance_hours")


def variants() -> dict[str, object]:
    """The line as it is, and with one station 10% faster or jamming half as often."""
    line = factory.line_in_3d(enterprise(), LINE)
    out = {"as it is": line}
    for i, station in enumerate(line.stations):
        for label, values in (
            ("10% faster", {"process_seconds": station.process_seconds * 0.9}),
            ("half the jams", {"jam_share": station.jam_share * 0.5}),
        ):
            stations = list(line.stations)
            stations[i] = station.model_copy(update=values)
            out[f"{station.name}: {label}"] = line.model_copy(update={"stations": stations})
    return out


def _units(line, seed: int, steady: bool) -> int:
    found = measure.measure(line, HOURS, seed, steady)
    return found.good + found.bad


def stations() -> None:
    lines = variants()
    wanted = [(name, seed, False) for name in lines for seed in LINE_SEEDS]
    wanted += [(name, 0, True) for name in lines]
    with ThreadPoolExecutor(4) as pool:
        units = dict(zip(wanted, pool.map(lambda w: _units(lines[w[0]], w[1], w[2]), wanted), strict=True))

    def paper(line) -> float:
        return max(s.process_seconds + s.jam_share * s.jam_seconds for s in line.stations)

    base = lines["as it is"]
    # What a unit takes beyond the longest process: carrying it on, read from the line without variation.
    transport = HOURS * 3600 / units["as it is", 0, True] - max(s.process_seconds for s in base.stations)
    found = {}
    for name, line in lines.items():
        gains = [units[name, s, False] / units["as it is", s, False] - 1 for s in LINE_SEEDS]
        middle, low, high = Criterion("", gains).interval()
        steady = units[name, 0, True] / units["as it is", 0, True] - 1
        calculated = (paper(base) + transport) / (paper(line) + transport) - 1
        found[name] = {"gain": middle, "low": low, "high": high, "steady": steady, "paper": calculated}
    found["as it is"]["performance"] = (
        mean(units["as it is", s, False] for s in LINE_SEEDS) / units["as it is", 0, True]
    )
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(found, indent=2))
    print("| Change | Output, simulated (95% interval) | without variation | calculated on paper |")
    for name, f in found.items():
        span = f"{f['gain']:+.1%} ({f['low']:+.1%} to {f['high']:+.1%})"
        print(f"| {name} | {span} | {f['steady']:+.1%} | {f['paper']:+.1%} |")


def _year(seed: int, policy: dict, speed: float | None, demand: float) -> dict:
    scenario = load_scenario("baseline")
    sections = {"policy": policy, "demand": {"season": [s * demand for s in scenario.demand.season]}}
    if speed:
        sections["production"] = {"performance": scenario.production.performance | {LINE: speed}}
    found = measures(simulate(change(scenario, sections), seed).events)
    return {key: found[key] for key in SHOWN}


def _compare(arms: dict[str, tuple[dict, float | None]], demand: float = 1.0) -> None:
    wanted = [(s, a) for a in arms for s in SEEDS]
    results = dict(zip(wanted, run_all(_year, [(s, *arms[a], demand) for s, a in wanted]), strict=True))
    first = next(iter(arms))
    for arm in list(arms)[1:]:
        for key in SHOWN:
            today = mean(results[s, first][key] for s in SEEDS)
            middle, low, high = Criterion("", [results[s, arm][key] - results[s, first][key] for s in SEEDS]).interval()
            print(f"{arm:40}{key:22}today {today:>14,.3f}  change {middle:>+12,.3f} ({low:+,.3f} to {high:+,.3f})")


def company(gains: dict[str, float]) -> None:
    speed = measure.stored()[LINE]
    arms = {"as measured": ({}, None)} | {name: ({}, min(1.0, speed * (1 + g))) for name, g in gains.items()}
    _compare(arms)
    # Added after the normal year showed little money in a faster line: the same with a fifth more demand.
    print("\nDemand +20%")
    _compare(arms, demand=1.2)


def service() -> None:
    _compare({f"service interval x{f}": ({"service_interval_factor": f}, None) for f in (1, 1.5, 2)})


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "stations":
        stations()
    elif step == "service":
        service()
    else:
        company({name: float(gain) for name, gain in (a.rsplit("=", 1) for a in sys.argv[2:])})
