"""Run the simulation, write the event log, and report what happened."""

import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from opslab.profile import Enterprise
from opslab.sim.calendar import is_working_day
from opslab.sim.world import START, Event, World

RUNS = Path(__file__).resolve().parents[3] / "data" / "runs"


def _serialize(value):
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%dT%H:%M:%S}"
    return value.isoformat()


def simulate(enterprise: Enterprise, until: date, seed: int, book=None, log=print, runs: Path = RUNS):
    """Return the finished world and the path of its event log. `book` records each event elsewhere."""
    folder = runs / f"{until}-seed{seed}{'' if book else '-no-erp'}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "events.jsonl"
    month = None
    with path.open("w") as file:

        def emit(event: Event) -> None:
            nonlocal month
            if event.time.month != month:
                month = event.time.month
                log(f"{event.time:%B %Y}")
            documents = book(event) if book else []
            record = {"time": event.time, "activity": event.activity, "case": event.case, "actor": event.actor}
            record |= {"data": event.data} | ({"documents": documents} if documents else {})
            file.write(json.dumps(record, default=_serialize) + "\n")
            file.flush()

        world = World(enterprise, seed, emit)
        world.run(until)
    return world, path


def report(world: World, until: date) -> str:
    company = world.enterprise.company
    days = sum(is_working_day(START + timedelta(days=i)) for i in range((until - START).days + 1))
    out = ["Orders due in the period, shipped on time"]
    for segment in ("oem", "b2b", "own"):
        due = [o for o in world.sales_orders if world.customers[o.customer].segment == segment and o.due <= until]
        on_time = sum(bool(o.shipped) and o.shipped.date() <= o.due for o in due)
        out.append(f"  {segment:5}{on_time:5} of {len(due):<5}{on_time / len(due) if due else 0:5.0%}")
    out.append("Line utilization")
    for line in world.lines.values():
        available = days * line.shifts * company.hours_per_shift * 60
        out.append(f"  {line.id}   {world.busy_minutes[line.id] / available:5.0%}  {line.name}")
    shipped = Counter()
    for order in world.sales_orders:
        if order.shipped:
            shipped[order.product] += order.qty
    revenue = sum(units * world.products[p].price for p, units in shipped.items())
    out.append(f"Shipped value  {company.currency} {revenue / 1e6:.2f} million")
    return "\n".join(out)
