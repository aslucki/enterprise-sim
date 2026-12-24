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


class History:
    """A run that can be taken further a piece at a time, writing its log as it goes.

    `book` records each event elsewhere as it happens. Without `runs` nothing is written to disk. A booked run lives
    in one place, `runs/erp`, because there is one ERPNext. With `resume` the run is replayed from the start: events
    already in its log are not booked again, only those after them.
    """

    def __init__(
        self,
        enterprise: Enterprise,
        seed: int,
        scenario: Scenario | None = None,
        book=None,
        log=print,
        runs: Path | None = RUNS,
        resume: bool = False,
        cutover: dict[str, datetime] | None = None,
    ):
        """The folder of a run is named after its first `run`, so it is chosen there."""
        self.enterprise, self.seed, self.scenario, self.book, self.log = enterprise, seed, scenario, book, log
        self.runs, self.resume, self.cutover = runs, resume, cutover
        self.name = scenario.name if scenario else "calm"
        self.events: list[Event] = []
        self.sim: Simulation | None = None
        self.path = self.file = self.month = None
        self.done: list[dict] = []
        self.taken_over: dict = {}  # processes no longer done by the company's people, as written in run.json

    def _open(self, until: date) -> None:
        handovers: list = []
        if self.runs:
            folder = self.runs / ("erp" if self.book else f"{self.name}-{until}-seed{self.seed}-no-erp")
            folder.mkdir(parents=True, exist_ok=True)
            self.path = folder / "events.jsonl"
            if self.resume:
                self.done = read_log(self.path)
                if (folder / "run.json").exists():
                    self.taken_over = json.loads((folder / "run.json").read_text()).get("cutover", {})
                handovers = handover.read(folder / HANDOVERS)
            elif self.book:
                (folder / HANDOVERS).unlink(missing_ok=True)
                (folder / "run.json").write_text(json.dumps({"scenario": self.name, "seed": self.seed}))
            self.file = self.path.open("a" if self.resume else "w")
        records = None
        if hasattr(self.book, "procurement"):
            log_path = self.path.parent / READINGS if self.path else None
            records = Systems(self.book, log_path, self.resume, replaying=lambda: len(self.events) < len(self.done))
        cutover = self.cutover or {p: datetime.fromisoformat(since) for p, since in self.taken_over.items()}
        self.sim = Simulation(self.enterprise, self.seed, self._emit, self.scenario, handovers, records, cutover)

    def _emit(self, event: Event) -> None:
        position = len(self.events)
        self.events.append(event)
        if position < len(self.done):
            booked = dict(self.done[position])
            documents = booked.pop("documents", [])
            if _record(event) != booked:
                raise Diverged(
                    f"replay differs from the booked history at event {position + 1} ({event.time:%Y-%m-%d}): "
                    "the code, the company definition or the scenario changed. Reset ERPNext and simulate again."
                )
            self.book.remember(event, documents)
            return
        if self.book and (event.time.year, event.time.month) != self.month:
            self.month = event.time.year, event.time.month
            self.log(f"{event.time:%B %Y}")
        documents = self.book(event) if self.book else []
        if self.file:
            record = _record(event) | ({"documents": documents} if documents else {})
            self.file.write(json.dumps(record) + "\n")
            self.file.flush()

    def run(self, until: date, stop: datetime | None = None) -> Run:
        """Go on to the end of `until`, or to `stop`: a moment within that day, normally now."""
        if self.sim is None:
            self._open(until)
        self.sim.run(until, stop)
        if len(self.events) < len(self.done):
            raise Diverged(f"ERPNext already holds history after {stop or until}")
        if self.book and self.path:
            reached = stop or datetime.combine(until + timedelta(days=1), datetime.min.time())
            settings = {"scenario": self.name, "seed": self.seed, "reached": reached.isoformat(timespec="seconds")}
            if self.taken_over:
                settings["cutover"] = self.taken_over
            (self.path.parent / "run.json").write_text(json.dumps(settings))
        return Run(self.sim, self.events, self.path)

    def close(self) -> None:
        if self.file:
            self.file.close()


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
    """One `History` from its start to the end of `until`, or to `stop`."""
    history = History(enterprise, seed, scenario, book, log, runs, resume, cutover)
    try:
        return history.run(until, stop)
    finally:
        history.close()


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
