"""Run the simulation, write the event log, and report what happened."""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from opslab.profile import Enterprise
from opslab.sim import handover
from opslab.sim.calendar import is_working_day, months
from opslab.sim.kernel import START, Event
from opslab.sim.measures import measure, table
from opslab.sim.records import Diverged, Systems
from opslab.sim.scenario import Scenario
from opslab.sim.simulation import Simulation

RUNS = Path(__file__).resolve().parents[3] / "data" / "runs"
HANDOVERS = "handover.json"
READINGS = "readings.jsonl"


@dataclass
class Run:
    sim: Simulation
    events: list[Event]
    log: Path | None


def _serialize(value):
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%dT%H:%M:%S}"
    return value.isoformat()


def _record(event: Event) -> dict:
    record = {"time": event.time, "activity": event.activity, "case": event.case, "actor": event.actor}
    return json.loads(json.dumps(record | {"data": event.data}, default=_serialize))


def read_log(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def simulate(
    enterprise: Enterprise,
    until: date,
    seed: int,
    scenario: Scenario | None = None,
    book=None,
    log=print,
    runs: Path | None = RUNS,
    resume: bool = False,
    stop: datetime | None = None,
    cutover: dict[str, datetime] | None = None,
) -> Run:
    """`book` records each event elsewhere as it happens. Without `runs` nothing is written to disk.

    A booked run lives in one place, `runs/erp`, because there is one ERPNext. With `resume` the same run is
    replayed from the start: events already in its log are not booked again, only those after them. `stop` ends it
    at a moment within the last day, normally now.
    """
    events: list[Event] = []
    name = scenario.name if scenario else "calm"
    path = file = month = None
    done: list[dict] = []
    handovers: list = []
    taken_over: dict = {}  # processes no longer done by the company's people, as written in run.json
    if runs:
        folder = runs / ("erp" if book else f"{name}-{until}-seed{seed}-no-erp")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "events.jsonl"
        if resume:
            done = read_log(path)
            if (folder / "run.json").exists():
                taken_over = json.loads((folder / "run.json").read_text()).get("cutover", {})
            handovers = handover.read(folder / HANDOVERS)
        elif book:
            (folder / HANDOVERS).unlink(missing_ok=True)
            (folder / "run.json").write_text(json.dumps({"scenario": name, "seed": seed}))
        file = path.open("a" if resume else "w")

    def emit(event: Event) -> None:
        nonlocal month
        position = len(events)
        events.append(event)
        if position < len(done):
            booked = dict(done[position])
            documents = booked.pop("documents", [])
            if _record(event) != booked:
                raise Diverged(
                    f"replay differs from the booked history at event {position + 1} ({event.time:%Y-%m-%d}): "
                    "the code, the company definition or the scenario changed. Reset ERPNext and simulate again."
                )
            book.remember(event, documents)
            return
        if book and (event.time.year, event.time.month) != month:
            month = event.time.year, event.time.month
            log(f"{event.time:%B %Y}")
        documents = book(event) if book else []
        if file:
            record = _record(event) | ({"documents": documents} if documents else {})
            file.write(json.dumps(record) + "\n")
            file.flush()

    records = None
    if hasattr(book, "procurement"):
        log_path = path.parent / READINGS if path else None
        records = Systems(book, log_path, resume, replaying=lambda: len(events) < len(done))

    cutover = cutover or {process: datetime.fromisoformat(since) for process, since in taken_over.items()}
    sim = Simulation(enterprise, seed, emit, scenario, handovers, records, cutover)
    try:
        sim.run(until, stop)
        if len(events) < len(done):
            raise Diverged(f"ERPNext already holds history after {stop or until}")
        if book and path:
            reached = stop or datetime.combine(until + timedelta(days=1), datetime.min.time())
            settings = {"scenario": name, "seed": seed, "reached": reached.isoformat(timespec="seconds")}
            if taken_over:
                settings["cutover"] = taken_over
            (path.parent / "run.json").write_text(json.dumps(settings))
    finally:
        if file:
            file.close()
    return Run(sim, events, path)


def report(run: Run, until: date) -> str:
    """Month by month, so that the start-up weeks of a run are visible for what they are."""
    enterprise = run.sim.enterprise
    columns = {}
    for year, month, following in months(START):
        first = date(year, month, 1)
        if first > until:
            break
        label = f"{first:%b}" if until.year == START.year else f"{first:%b %y}"
        columns[label] = measure(enterprise, run.events, min(until, following - timedelta(days=1)), first)
    # A terminal holds about a year of columns.
    columns = dict(list(columns.items())[-12:])
    columns["total"] = measure(enterprise, run.events, until)
    days = sum(is_working_day(START + timedelta(days=i)) for i in range((until - START).days + 1))
    lines = ["Line utilization"]
    for line in run.sim.world.plant.lines.values():
        available = days * line.shifts * enterprise.company.hours_per_shift * 60
        lines.append(f"  {line.id}   {run.sim.world.plant.busy_minutes[line.id] / available:5.0%}  {line.name}")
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
