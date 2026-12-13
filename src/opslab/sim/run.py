"""Run the simulation, write the event log, and report what happened."""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from opslab.profile import Enterprise
from opslab.sim.calendar import is_working_day
from opslab.sim.measures import measure, table
from opslab.sim.scenario import Scenario
from opslab.sim.world import START, Event, World

RUNS = Path(__file__).resolve().parents[3] / "data" / "runs"


@dataclass
class Run:
    world: World
    events: list[Event]
    log: Path | None


def _serialize(value):
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%dT%H:%M:%S}"
    return value.isoformat()


def simulate(
    enterprise: Enterprise,
    until: date,
    seed: int,
    scenario: Scenario | None = None,
    book=None,
    log=print,
    runs: Path | None = RUNS,
) -> Run:
    """`book` records each event elsewhere as it happens. Without `runs` nothing is written to disk."""
    events: list[Event] = []
    path = file = month = None
    if runs:
        name = scenario.name if scenario else "calm"
        folder = runs / f"{name}-{until}-seed{seed}{'' if book else '-no-erp'}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "events.jsonl"
        file = path.open("w")

    def emit(event: Event) -> None:
        nonlocal month
        if book and event.time.month != month:
            month = event.time.month
            log(f"{event.time:%B %Y}")
        documents = book(event) if book else []
        events.append(event)
        if file:
            record = {"time": event.time, "activity": event.activity, "case": event.case, "actor": event.actor}
            record |= {"data": event.data} | ({"documents": documents} if documents else {})
            file.write(json.dumps(record, default=_serialize) + "\n")
            file.flush()

    world = World(enterprise, seed, emit, scenario)
    try:
        world.run(until)
    finally:
        if file:
            file.close()
    return Run(world, events, path)


def report(run: Run, until: date) -> str:
    """Month by month, so that the start-up weeks of a run are visible for what they are."""
    enterprise = run.world.enterprise
    columns = {}
    for month in range(1, until.month + 1):
        first = date(START.year, month, 1)
        last = min(until, date(first.year + month // 12, month % 12 + 1, 1) - timedelta(days=1))
        columns[f"{first:%b}"] = measure(enterprise, run.events, last, first)
    columns["total"] = measure(enterprise, run.events, until)
    days = sum(is_working_day(START + timedelta(days=i)) for i in range((until - START).days + 1))
    lines = ["Line utilization"]
    for line in run.world.lines.values():
        available = days * line.shifts * enterprise.company.hours_per_shift * 60
        lines.append(f"  {line.id}   {run.world.busy_minutes[line.id] / available:5.0%}  {line.name}")
    return table(columns) + "\n\n" + "\n".join(lines)


def compare(enterprise: Enterprise, scenarios: list[Scenario], seeds: range, until: date, since: date) -> str:
    """The same chances under each scenario, averaged over several seeds."""
    columns = {}
    for scenario in scenarios:
        results = [
            measure(enterprise, simulate(enterprise, until, seed, scenario, runs=None).events, until, since)
            for seed in seeds
        ]
        columns[scenario.name] = {key: sum(r[key] for r in results) / len(results) for key in results[0]}
    return table(columns)
