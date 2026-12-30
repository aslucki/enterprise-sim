"""The figures the video shows: the company definition, a supplier stop week by week (from runs of the fast
simulator) and the line study (from its stored results). Writes video/src/data.json.

uv run python video/scripts/data.py      # after `python -m opslab.validation.line stations`
"""

import json
from pathlib import Path
from statistics import mean

from opslab import economics
from opslab.profile import load
from opslab.validation import behaviour
from opslab.validation.common import enterprise as shared
from opslab.validation.common import run_all

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "video" / "src" / "data.json"
STATIONS = ROOT / "data" / "validation" / "line-stations.json"
WEEKS = range(-4, 13)


def company(enterprise):
    demand = economics.demand(enterprise)
    price = {p.id: p.price for p in enterprise.products}
    return {
        "name": enterprise.company.name,
        "people": sum(d.headcount for d in enterprise.departments),
        "revenue": sum(qty * price[p] for p, qty in demand.items()),
        "lines": len(enterprise.lines),
        "suppliers": len(enterprise.suppliers),
    }


def stop():
    """What the motor supplier's stop adds in each week, over the same years without it."""
    names = ("baseline", "motor supplier stops")
    wanted = [(seed, name) for name in names for seed in behaviour.SEEDS]
    found = dict(zip(wanted, run_all(behaviour._one, wanted), strict=True))
    return {
        key: [
            mean(found[s, names[1]]["weekly"][key][w] - found[s, names[0]]["weekly"][key][w] for s in behaviour.SEEDS)
            for w in WEEKS
        ]
        for key in behaviour.SHOWS
    }


def stations(enterprise):
    found = json.loads(STATIONS.read_text())
    line = next(line for line in enterprise.lines if line.id == "L2")
    return [
        {"name": s.name, "kind": kind, **{k: found[f"{s.name}: {kind}"][k] for k in ("gain", "low", "high", "paper")}}
        for kind in ("10% faster", "half the jams")
        for s in line.stations
    ]


def main():
    enterprise = shared()
    data = {
        "company": company(load()),
        "weeks": list(WEEKS),
        "stop": stop(),
        "stations": stations(enterprise),
    }
    OUT.write_text(json.dumps(data))
    print(data["company"])


if __name__ == "__main__":
    main()
