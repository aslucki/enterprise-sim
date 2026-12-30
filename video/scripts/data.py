"""What the video shows, from runs of the fast simulator: one working day, one order from start to payment, the motor
stock through a supplier's stop and the same stop with more motors held. Writes video/src/data.json.

uv run python video/scripts/data.py
"""

import json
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

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "video" / "src" / "data.json"
SEED, UNTIL = 1, date(2026, 11, 30)
DAY = date(2026, 10, 19)
MOTORS = {"part_safety_days_by_part": {"motor-micro": 30, "motor-drive": 30}}


def changed(policy):
    scenario = load_scenario("motor-crisis")
    if policy:
        scenario = scenario.model_copy(update={"policy": scenario.policy.model_copy(update=policy)})
    return scenario


def run(enterprise, policy=None):
    """The events of a year with the supplier's stop, and the stock of micro motors at the end of each week."""
    events, stock = [], []
    sim = Simulation(enterprise, SEED, events.append, scenario=changed(policy))
    day = date(2026, 1, 4)
    while day <= UNTIL:
        sim.run(day)
        stock.append([day.isoformat(), round(sim.world.plant.part_stock["motor-micro"])])
        day += timedelta(days=7)
    return events, stock


# What one day of the event log looks like: the first event of each of these activities, in plain words.
SENTENCES = {
    "work order released": ("Planning", lambda c, d: f"releases {c}: {d['qty']:,} units, {d['product']}"),
    "maintenance started": ("Maintenance", lambda c, d: f"starts servicing a station on line {d['line']}"),
    "sales order received": ("Customer", lambda c, d: f"orders {d['qty']:,} units, {d['product']}"),
    "production started": ("Production", lambda c, d: f"line starts {c}: {d['qty']:,} units, {d['product']}"),
    "line broke down": ("Production", lambda c, d: "line L2 breaks down"),
    "goods received": ("Warehouse", lambda c, d: f"receives the delivery for {c}"),
    "line repaired": ("Maintenance", lambda c, d: f"repairs it after {d['hours'] * 60:.0f} minutes"),
    "line waited for parts": ("Production", lambda c, d: f"a line reports {d['hours']:.0f} hours waiting for parts"),
    "purchase order sent": ("Purchasing", lambda c, d: f"sends {c} to a supplier"),
    "sales order entered": ("Sales", lambda c, d: f"enters the order as {c}"),
    "goods shipped": ("Warehouse", lambda c, d: f"ships {d['qty']:,} units, {d['product']}"),
    "sales invoice issued": ("Finance", lambda c, d: f"invoices a customer, EUR {d['amount']:,.0f}"),
    "supplier wrote": ("Supplier", lambda c, d: f"confirms {c}: arrives {d['expected']:%-d %B}"),
    "quotation lost": ("Sales", lambda c, d: "loses a quotation to a competitor"),
    "nonconformity opened": ("Quality", lambda c, d: f"finds {d['qty']:,} defective parts from a supplier"),
    "complaint received": ("Customer", lambda c, d: "complains about a defective unit"),
    "mail read": ("Purchasing", lambda c, d: f"reads the supplier's message about {c}"),
}
TROUBLE = {"line broke down", "line waited for parts", "quotation lost", "nonconformity opened", "complaint received"}


def one_day(enterprise, events):
    names = {p.id: p.name.lower().replace("hvac", "HVAC").replace("herschel", "Herschel") for p in enterprise.products}
    seen, rows = set(), []
    for e in events:
        if e.time.date() == DAY and e.activity in SENTENCES and e.activity not in seen:
            seen.add(e.activity)
            who, say = SENTENCES[e.activity]
            data = e.data | ({"product": names[e.data["product"]]} if "product" in e.data else {})
            rows.append([f"{e.time:%H:%M}", who, say(e.case, data), e.activity in TROUBLE])
    return rows


def journey(enterprise, events):
    log = [{"time": e.time, "activity": e.activity, "case": e.case, "data": e.data, "actor": e.actor} for e in events]
    steps = chain(log, pick(log, enterprise))
    return [{"time": e["time"].isoformat(), "activity": e["activity"]} for e in steps]


def judged(job):
    policy, seed = job
    enterprise = load()
    events = simulate(enterprise, UNTIL, seed, changed(policy), runs=None).events
    return measure(enterprise, events, UNTIL, SINCE)


def rerun():
    """The stop as the company is today and with six weeks of motors held, averaged over 20 seeds."""
    with ProcessPoolExecutor(4) as pool:
        out = []
        for policy in (None, MOTORS):
            found = list(pool.map(judged, [(policy, seed) for seed in range(1, 21)]))
            out.append({k: sum(r[k] for r in found) / 20 for k in ("on_time_oem", "waiting_hours", "stock")})
    return out


def main():
    enterprise = load()
    events, stock = run(enterprise)
    demand = economics.demand(enterprise)
    data = {
        "company": {
            "name": enterprise.company.name,
            "people": sum(d.headcount for d in enterprise.departments),
            "revenue": sum(qty * p.price for p in enterprise.products for q, qty in demand.items() if q == p.id),
            "lines": len(enterprise.lines),
        },
        "day": one_day(enterprise, events),
        "journey": journey(enterprise, events),
        "events": len(events),
        "outage": [
            o.isoformat()
            for o in (
                load_scenario("motor-crisis").supply.outages[0].start,
                load_scenario("motor-crisis").supply.outages[0].end,
            )
        ],
        "stock": stock,
        "buffered": run(enterprise, MOTORS)[1],
        "rerun": rerun(),
    }
    OUT.write_text(json.dumps(data))
    for row in data["day"]:
        print(*row)
    print(data["company"], data["rerun"], sep="\n")


if __name__ == "__main__":
    main()
