"""The company's money: cash and overdraft, what is owed either way, fixed assets, the budget and the cash forecast."""

from collections import Counter
from datetime import date, timedelta

from opslab import economics
from opslab.profile import Enterprise, income_account
from opslab.sim.taxes import payroll

PAYMENTS = ("supplier paid", "vat paid", "salaries and overheads paid", "social insurance paid", "payroll tax paid",
            "income tax paid", "investment paid")  # fmt: skip
FORECAST_WEEKS = 13
PURCHASES_UNSEEN_AFTER = 8  # weeks; further out, material bills are for orders not yet placed


class Finance:
    def __init__(self, enterprise: Enterprise, opening_cash: float, start: date):
        self.enterprise = enterprise
        self.rules = enterprise.finance
        self.cash = opening_cash
        self.limit = self.rules.overdraft.limit
        self.interest = 0.0  # accrued and not yet charged
        self.since = start
        self.receivables: dict[str, tuple[date, float]] = {}
        self.payables: dict[str, tuple[date, float]] = {}
        self.overdue: dict[str, str] = {}  # purchase: supplier still unpaid after the due date
        self.actual: Counter = Counter()  # (year, month, item) in EUR, as earned and used rather than paid
        self.assets = [
            {"name": a.name, "left": a.cost * (1 - a.written_off), "monthly": a.cost / a.life_years / 12}
            for a in self.rules.assets
        ]
        self.lowest_forecast = opening_cash

    # What happens

    def observe(self, day: date, activity: str, case: str, data: dict) -> None:
        """Keep money and results in step with an event."""
        self.accrue(day)
        month = day.year, day.month
        match activity:
            case "sales invoice issued":
                self.receivables[case] = data["due"], data["amount"]
            case "customer paid":
                self.receivables.pop(case, None)
                self.cash += data["amount"]
            case "supplier invoice booked":
                self.payables[case] = data["due"], data["amount"]
            case "goods shipped":
                self.actual[*month, "revenue"] += data["value"]
                self.actual[*month, "materials"] += data["material_cost"]
            case "production finished":
                product = next(p for p in self.enterprise.products if p.id == data["product"])
                self.actual[*month, "materials"] += data["scrap"] * economics.material_cost(self.enterprise, product)
            case "monthly costs booked":
                costs = data["costs"]
                self.actual[*month, "personnel"] += sum(
                    d["gross"] + d["employer"] for d in costs["departments"].values()
                )
                self.actual[*month, "overheads"] += sum(costs[k] for k in ("other", "penalties", "claims", "freight"))
            case "depreciation posted":
                self.actual[*month, "depreciation"] += sum(data["amounts"].values())
            case "interest charged":
                self.actual[*month, "interest"] += data["amount"]
                self.cash -= data["amount"]
                self.interest = 0.0
        if activity in PAYMENTS:
            self.cash -= data["amount"]
            if activity == "supplier paid":
                self.payables.pop(case, None)
                self.overdue.pop(case, None)

    def accrue(self, day: date) -> None:
        self.interest += max(0.0, -self.cash) * self.rules.overdraft.interest * max(0, (day - self.since).days) / 365
        self.since = max(self.since, day)

    def can_pay(self, amount: float) -> bool:
        return self.cash - amount >= -self.limit

    # Fixed assets

    def buy(self, investment) -> None:
        monthly = investment.cost / investment.life_years / 12
        self.assets.append({"name": investment.name, "left": investment.cost, "monthly": monthly})

    def depreciate(self) -> float:
        total = 0.0
        for asset in self.assets:
            amount = min(asset["monthly"], asset["left"])
            asset["left"] -= amount
            total += amount
        return round(total, 2)

    # Plan

    def budget(self, season: list[float], pln_per_eur: float) -> list[tuple[str, str, list[float]]]:
        """The year's plan by cost centre and account, a figure in EUR for each month.

        Cost centres are lines for sales and materials, departments for pay, and "main" for the rest.
        """
        enterprise = self.enterprise
        products = {p.id: p for p in enterprise.products}
        yearly: Counter = Counter()
        for customer in enterprise.customers:
            for product, units in customer.demand.items():
                line = products[product].line
                yearly[line, income_account(customer.country)] += units * products[product].price
                yearly[line, "710"] += units * economics.material_cost(enterprise, products[product])
        rows = [(centre, account, [total * season[m] / 12 for m in range(12)])
                for (centre, account), total in sorted(yearly.items())]  # fmt: skip
        for d in enterprise.departments:
            pay = payroll(d.headcount * d.annual_cost / 12, d.headcount, pln_per_eur)
            rows += [(d.id, "405", [pay["gross"]] * 12), (d.id, "406", [pay["employer"]] * 12)]
        depreciation, monthly = [], sum(a["monthly"] for a in self.assets)
        for month in range(1, 13):
            bought = [i for i in self.rules.investments if i.month < month]
            depreciation.append(monthly + sum(i.cost / i.life_years / 12 for i in bought))
        rows += [("main", "403", [enterprise.company.other_annual_costs / 12] * 12), ("main", "400", depreciation)]
        return [(centre, account, [round(v, 2) for v in values]) for centre, account, values in rows]

    def forecast(self, monday: date, sales: list[float], deliveries: list, monthly_costs: float) -> list[tuple]:
        """Cash at the end of each of the next weeks, from what is owed, on order and expected.

        `sales` is the value expected to be shipped each week, `deliveries` the goods on order as (due for payment,
        amount). Taxes on profit and sales are left out, as a simple forecast does.
        """
        enterprise = self.enterprise
        terms = Counter()
        for customer in enterprise.customers:
            for product, units in customer.demand.items():
                price = next(p.price for p in enterprise.products if p.id == product)
                terms[customer.payment_days] += units * price
        lag = round(sum(days * v for days, v in terms.items()) / sum(terms.values()) / 7)
        materials = economics.income_statement(enterprise)["materials"] / 52
        balance, weeks = self.cash, []
        for i in range(FORECAST_WEEKS):
            start, end = monday + timedelta(weeks=i), monday + timedelta(weeks=i + 1)

            def within(due: date, start=start, end=end, first=not i) -> bool:
                return due < end if first else start <= due < end

            balance += sum(amount for due, amount in self.receivables.values() if within(due))
            if i >= lag:
                balance += sales[min(i - lag, len(sales) - 1)]
            bills = sum(amount for due, amount in self.payables.values() if within(due))
            bills += sum(amount for due, amount in deliveries if within(due))
            # Far out, what is on order is only part of what will have to be paid for.
            balance -= max(bills, materials) if i >= PURCHASES_UNSEEN_AFTER else bills
            if any((start + timedelta(days=d)).day == 10 for d in range(7)):
                balance -= monthly_costs
            balance -= sum(
                v.cost for v in self.rules.investments
                if any((start + timedelta(days=d)) == date(start.year, v.month, 10) for d in range(7))
            )  # fmt: skip
            weeks.append((start, round(balance, 2)))
        self.lowest_forecast = min(b for _, b in weeks)
        return weeks
