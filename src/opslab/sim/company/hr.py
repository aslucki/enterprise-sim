"""HR: who has left, hiring successors, and what the people at hand can do this week."""

from datetime import timedelta

from opslab.sim.calendar import working_day_from


class HumanResources:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel

    def staffing(self) -> None:
        """Every Monday: who has left, and how much of each department's work the people at hand can do."""
        people, kernel = self.company.people, self.kernel
        for person, days in people.leavers():
            kernel.emit("employee left", person.name, "HR", name=person.name, department=person.department)
            day = working_day_from(kernel.now.date() + timedelta(days=days))
            post = person.department
            kernel.later(kernel.moment(day, 8), lambda d=post: self.hire(people.next_name(), d))
        week = people.week(kernel.now.date())
        for department, cost in week.overtime_eur.items():
            self.company.finance.overtime_due[department] += cost
        kernel.emit("staffing", f"WEEK-{kernel.now.date().isoformat()}", "HR", employed=week.employed,
                    present=week.present, filled={k: round(v, 3) for k, v in week.filled.items()},
                    cover={k: round(v, 3) for k, v in week.cover.items()},
                    overtime_eur=round(sum(week.overtime_eur.values()), 2))  # fmt: skip

    def hire(self, name: str, department: str) -> None:
        self.company.finance.recruiting_due += self.company.people.join(name, department, self.kernel.now.date())
        self.kernel.emit("employee hired", name, "HR", name=name, department=department)
