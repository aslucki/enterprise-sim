"""The people, as capacity: who is employed, who is at work this week, and what overtime makes up."""

import random
from dataclasses import dataclass
from datetime import date

from opslab.profile import Enterprise
from opslab.sim.scenario import Staffing

OPERATORS = "manufacturing"  # the department whose direct operators man the lines
OVERTIME_PREMIUM = 1.5  # an hour of overtime against an ordinary one


def names(enterprise: Enterprise):
    """Invented people, the same every time: first those who work there, then those who will be hired."""
    taken = {name for d in enterprise.departments for name in d.technicians}
    every = [f"{first} {last}" for last in enterprise.last_names for first in enterprise.first_names]
    random.Random("people").shuffle(every)
    yield from (name for name in every if name not in taken)


def opening_staff(enterprise: Enterprise) -> list[tuple[str, str]]:
    """(name, department) of everyone employed on the first day."""
    supply = names(enterprise)
    return [
        (name, d.id)
        for d in enterprise.departments
        for name in d.technicians + [next(supply) for _ in range(d.headcount - len(d.technicians))]
    ]


@dataclass
class Person:
    name: str
    department: str
    since: date


@dataclass
class Week:
    employed: dict[str, int]
    present: dict[str, int]
    filled: dict[str, float]  # work to be done that the people present can do
    cover: dict[str, float]  # the same with overtime; 1 is all of it
    overtime_eur: dict[str, float]


class Staff:
    def __init__(self, enterprise: Enterprise, rules: Staffing, overtime_limit: float, extra_operators: float,
                 seed: int, start: date):  # fmt: skip
        self.enterprise, self.rules, self.overtime_limit = enterprise, rules, overtime_limit
        self.departments = {d.id: d for d in enterprise.departments}
        self.positions = sum(line.crew * line.shifts for line in enterprise.lines)
        self.people = [Person(name, department, date.min) for name, department in opening_staff(enterprise)]
        self.supply = names(enterprise)
        for _ in self.people:
            next(self.supply, None)
        self.extra = [
            (next(self.supply), OPERATORS)
            for _ in range(round(extra_operators * self.departments[OPERATORS].direct_operators))
        ]
        self.safe = {name for d in enterprise.departments for name in d.technicians}
        self.absence = random.Random(f"{seed}-absence")
        self.leaving = random.Random(f"{seed}-turnover")
        # The share of each department's work that gets done, as of this week.
        self.cover = dict.fromkeys(self.departments, 1.0)

    def join(self, name: str, department: str, day: date) -> float:
        """Someone starts. Returns what finding and taking them on cost."""
        self.people.append(Person(name, department, day))
        return self.departments[department].annual_cost * self.rules.recruitment_cost

    def next_name(self) -> str:
        return next(self.supply)

    def leavers(self) -> list[tuple[Person, int]]:
        """Who goes this week, each with the days it takes to find a successor.

        Drawn per post rather than per person, so that different rules meet the same resignations.
        """
        gone = []
        for d in self.departments.values():
            yearly = self.rules.turnover.get(d.id, self.rules.turnover.get("other", 0.0))
            staff = [p for p in self.people if p.department == d.id and p.name not in self.safe]
            for _post in range(d.headcount):
                luck, days = self.leaving.random(), self.leaving.randint(*self.rules.recruit_days)
                pick = self.leaving.random()
                if luck < yearly / 52 and staff:
                    person = staff.pop(int(pick * len(staff)))
                    self.people.remove(person)
                    gone.append((person, days))
        return gone

    def usual_absence(self) -> float:
        return self.rules.sick_rate + sum(self.rules.holidays) / 12

    def week(self, monday: date) -> Week:
        rules = self.rules
        employed, present, filled, cover, overtime = {}, {}, {}, {}, {}
        for d in self.departments.values():
            staff = [p for p in self.people if p.department == d.id]
            share = rules.sick_rate * rules.sick_season[monday.month - 1] + rules.holidays[monday.month - 1]
            share = max(0.0, share + self.absence.gauss(0, rules.absence_spread))
            # A newcomer does part of a job while learning it.
            learning = sum((monday - p.since).days < rules.training_days for p in staff)
            able = len(staff) - learning * (1 - rules.training_productivity)
            if d.id == OPERATORS:
                # Planners and supervisors are not on the lines.
                able -= d.headcount - d.direct_operators
                needed = self.positions
            else:
                # Everyone else was hired with the usual absences in mind.
                needed = d.headcount * (1 - self.usual_absence())
            at_work = able * (1 - share)
            employed[d.id], present[d.id] = len(staff), round(len(staff) * (1 - share))
            filled[d.id] = min(1.0, at_work / needed)
            cover[d.id] = min(1.0, at_work * (1 + self.overtime_limit) / needed)
            extra_people = max(0.0, cover[d.id] - filled[d.id]) * needed
            overtime[d.id] = extra_people * d.annual_cost / 52 * OVERTIME_PREMIUM
        self.cover = cover
        return Week(employed, present, filled, cover, overtime)
