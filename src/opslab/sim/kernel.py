"""Simulated time, chance and the event log: what the world and the company both live in."""

import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

import simpy

from opslab.sim.calendar import is_working_day

START = date(2026, 1, 1)
STREAMS = ("timing", "demand", "levels", "forecast", "enquiries", "reviews", "supply", "payments", "quality",
           "complaints", "actions", "logistics", "mail", "buyer", "clerk", "post",
           "planner", "entry", "disputes", "intake", "confirmations",
           "losses", "booking")  # fmt: skip


@dataclass
class Event:
    time: datetime
    activity: str
    case: str  # groups the events of one order, purchase, work order or month
    actor: str
    data: dict = field(default_factory=dict)


class Kernel:
    def __init__(self, seed: int, emit, lines: list[str]):
        # Separate streams, so that changing one thing in an experiment does not reshuffle all the other chances.
        self.seed = seed
        self.chance = {name: random.Random(f"{seed}-{name}") for name in [*STREAMS, *lines]}
        self.env = simpy.Environment()
        self.counts = Counter()
        self.listeners = []  # told of every event before it is logged
        self.log = emit

    @property
    def now(self) -> datetime:
        return datetime.combine(START, time()) + timedelta(minutes=self.env.now)

    def until(self, moment: datetime):
        return self.env.timeout(max(0, (moment - self.now) / timedelta(minutes=1)))

    def moment(self, day: date, hour: int, spread_minutes: int = 45, stream: str = "timing") -> datetime:
        seconds = self.chance[stream].randrange(spread_minutes * 60)
        return datetime.combine(day, time(hour)) + timedelta(seconds=seconds)

    def emit(self, activity: str, case: str, actor: str, **data) -> None:
        for listen in self.listeners:
            listen(self.now.date(), activity, case, data)
        self.log(Event(self.now, activity, case, actor, data))

    def next_id(self, prefix: str) -> str:
        self.counts[prefix] += 1
        return f"{prefix}-{self.counts[prefix]:05d}"

    def later(self, moment: datetime, action) -> None:
        def process():
            yield self.until(moment)
            action()

        self.env.process(process())

    def daily(self, hour: int, action, weekday: int | None = None, stream: str = "timing") -> None:
        """Do something every working day, or on one weekday, around an hour."""

        def process():
            day = START
            while True:
                day += timedelta(days=1)
                if not is_working_day(day) or (weekday is not None and day.weekday() != weekday):
                    continue
                yield self.until(self.moment(day, hour, 20, stream))
                action()

        self.env.process(process())

    def run(self, last_day: date, stop: datetime | None = None) -> None:
        end = datetime.combine(last_day + timedelta(days=1), time())
        end = min(end, stop) if stop else end
        self.env.run(until=(end - datetime.combine(START, time())) / timedelta(minutes=1))
