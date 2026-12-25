"""The figures the video shows, from runs of the fast simulator. Writes video/src/data.json.

uv run python video/scripts/data.py
"""

import json
import subprocess
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from opslab import economics
from opslab.baseline import SINCE
from opslab.profile import load
from opslab.sim.measures import measure
from opslab.sim.run import simulate
from opslab.sim.scenario import load_scenario
from opslab.sim.simulation import Simulation
from opslab.trace import chain, pick

SEED, UNTIL = 1, date(2026, 11, 30)
MOTORS = {"part_safety_days_by_part": {"motor-micro": 30, "motor-drive": 30}}
ARMS = [
    ("As today", "motor-crisis", None),
    ("6 weeks of every part", "motor-crisis-buffered", None),
    ("6 weeks of motors only", "motor-crisis", MOTORS),
]
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "video" / "src" / "data.json"


def changed(name, policy):
    scenario = load_scenario(name)
    if policy:
        scenario = scenario.model_copy(update={"policy": scenario.policy.model_copy(update=policy)})
    return scenario


def judged(job):
    scenario, policy, seed = job
    enterprise = load()
    events = simulate(enterprise, UNTIL, seed, changed(scenario, policy), runs=None).events
    return measure(enterprise, events, UNTIL, SINCE)


def experiment():
    """The motor stop under each way of preparing for it, averaged over 20 seeds."""
    rows = []
    with ProcessPoolExecutor(6) as pool:
        for label, scenario, policy in ARMS:
            results = list(pool.map(judged, [(scenario, policy, seed) for seed in range(1, 21)]))
            average = {k: sum(r[k] for r in results) / 20 for k in ("on_time_oem", "profit_after_holding", "stock")}
            rows.append({"label": label, **average})
    return rows


def company(enterprise):
    demand = economics.demand(enterprise)
    price = {p.id: p.price for p in enterprise.products}
    revenue = {}
    for customer in enterprise.customers:
        value = sum(qty * price[p] for p, qty in customer.demand.items())
        revenue[customer.segment] = revenue.get(customer.segment, 0) + value
    return {
        "name": enterprise.company.name,
        "people": sum(d.headcount for d in enterprise.departments),
        "revenue": sum(qty * price[p] for p, qty in demand.items()),
        "segments": revenue,
        "lines": len(enterprise.lines),
        "products": len(enterprise.products),
        "suppliers": len(enterprise.suppliers),
    }


def usage(enterprise):
    """What the how-to scenes show: a scenario file, a real comparison and the stations of the 3D line."""
    command = ["uv", "run", "opslab", "compare", "baseline", "motor-crisis"]
    printed = subprocess.run(
        [*command, "--since", SINCE.isoformat(), "--until", UNTIL.isoformat()],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()  # fmt: skip
    wanted = ("average of", " ", "OEM orders", "Days late", "Late penalties", "Operating profit", "Hours waiting")
    line = next(line for line in enterprise.lines if line.id == "L2")
    measured = json.loads((ROOT / "factory" / "l2" / "measurement.json").read_text())
    return {
        "scenario": (ROOT / "scenarios" / "motor-crisis.yaml").read_text().strip(),
        "compare": [row for row in printed if row.startswith(wanted)],
        "stations": [{"name": s.name, "seconds": s.process_seconds, "jam": s.jam_share} for s in line.stations],
        "performance": measured["performance"],
    }


def run(enterprise, scenario, policy=None):
    """The events of a year, and the stock of micro motors at the end of each week."""
    scenario = changed(scenario, policy)
    events, stock = [], []
    sim = Simulation(enterprise, SEED, events.append, scenario=scenario)
    day = date(2026, 1, 4)
    while day <= UNTIL:
        sim.run(day)
        stock.append([day.isoformat(), round(sim.world.plant.part_stock["motor-micro"])])
        day += timedelta(days=7)
    return events, stock


def journey(enterprise, events):
    log = [{"time": e.time, "activity": e.activity, "case": e.case, "data": e.data, "actor": e.actor} for e in events]
    steps = chain(log, pick(log, enterprise))
    return [{"time": e["time"].isoformat(), "activity": e["activity"], "case": e["case"]} for e in steps]


def main():
    enterprise = load()
    events, crisis = run(enterprise, "motor-crisis")
    buffered = run(enterprise, "motor-crisis", MOTORS)[1]
    outage = load_scenario("motor-crisis").supply.outages[0]
    data = {
        "company": company(enterprise),
        "events": len(events),
        "journey": journey(enterprise, events),
        "outage": [outage.start.isoformat(), outage.end.isoformat()],
        "stock": crisis,
        "buffered": buffered,
        "experiment": experiment(),
        **usage(enterprise),
    }
    OUT.write_text(json.dumps(data))
    for step in data["journey"]:
        print(step["time"], step["activity"], step["case"])
    print(data["company"], data["experiment"], sep="\n")


if __name__ == "__main__":
    main()
