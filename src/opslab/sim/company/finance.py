"""The finance department: budget and cash forecast, payments, the month end and taxes."""

from collections import Counter
from datetime import date, timedelta

from opslab import economics, rates
from opslab.sim.calendar import is_working_day, months, working_day_from
from opslab.sim.company.ledger import Finance
from opslab.sim.kernel import START
from opslab.sim.taxes import CIT_RATE, payroll


class Accounts:
    def __init__(self, company, opening_cash: float | None, overdraft_limit: float | None):
        self.company, self.kernel = company, company.kernel
        enterprise = self.enterprise = company.enterprise
        self.products = {p.id: p for p in enterprise.products}
        self.parts = {p.id: p for p in enterprise.parts}
        self.suppliers = {s.id: s for s in enterprise.suppliers}
        self.money = Finance(
            enterprise, enterprise.finance.opening_cash if opening_cash is None else opening_cash, START
        )
        if overdraft_limit is not None:
            self.money.limit = overdraft_limit
        self.kernel.listeners.append(self.money.observe)
        self.published_rates = rates.load()
        # Estimated taxable profit by month, EUR; ERPNext computes the tax itself from its own ledger.
        self.profit: Counter = Counter()
        # Domestic VAT by month of invoice. Reverse-charged VAT on imports cancels itself out and never costs cash.
        self.output_vat: Counter = Counter()
        self.input_vat: Counter = Counter()
        # Owed and booked with the month's costs.
        self.penalties_due = 0.0
        self.claims_due = 0.0
        self.freight_due = 0.0
        self.recruiting_due = 0.0
        self.overtime_due: Counter = Counter()

    # What the other departments report

    def _month(self) -> tuple[int, int]:
        return self.kernel.now.year, self.kernel.now.month

    def sold(self, margin: float) -> None:
        self.profit[self._month()] += margin

    def premium_paid(self, amount: float) -> None:
        self.profit[self._month()] -= amount

    def scrapped(self, work, scrap: int) -> None:
        self.profit[self._month()] -= scrap * economics.material_cost(self.enterprise, self.products[work.product])

    def output_tax(self, amount: float) -> None:
        self.output_vat[self._month()] += amount

    def penalty_claimed(self, amount: float) -> None:
        self.penalties_due += amount

    def claim_accepted(self, amount: float) -> None:
        self.claims_due += amount

    def freight_charged(self, amount: float) -> None:
        self.freight_due += amount

    def owes(self, supplier: str) -> bool:
        """Whether a payment to the supplier is past its date."""
        return supplier in self.money.overdue.values()

    # Payments

    def book_supplier_invoice(self, case: str, supplier, value: float, payable: float) -> None:
        paid = working_day_from(self.kernel.now.date() + timedelta(days=supplier.payment_days))
        self.kernel.emit("supplier invoice booked", case, "finance", supplier=supplier.id, amount=payable, due=paid)
        self.input_vat[self._month()] += payable - value
        self.kernel.later(self.kernel.moment(paid, 11), lambda: self.pay_supplier(case, supplier.id, payable))

    def pay_supplier(self, case: str, supplier_id: str, amount: float) -> None:
        """Pay when due, unless that would take the overdraft past its limit; then try again a week later."""
        self.money.accrue(self.kernel.now.date())
        if self.money.can_pay(amount):
            self.kernel.emit("supplier paid", case, "finance", supplier=supplier_id, amount=amount)
            return
        if case not in self.money.overdue:
            self.money.overdue[case] = supplier_id
            self.kernel.emit("supplier payment postponed", case, "finance", supplier=supplier_id, amount=amount)
        later = working_day_from(self.kernel.now.date() + timedelta(days=7))
        self.kernel.later(self.kernel.moment(later, 11), lambda: self.pay_supplier(case, supplier_id, amount))

    # Planning

    def approve_budget(self) -> None:
        # One planning rate for the whole year, as a budget has.
        rate = rates.rate_for(self.kernel.now.date(), self.published_rates)
        rows = self.money.budget(self.company.season, rate)
        self.kernel.emit("budget approved", f"BUDGET-{START.year}", "finance", rows=rows)

    def forecast_cash(self) -> None:
        """Every Monday, the next thirteen weeks."""
        schedule, people = self.company.planning.schedule, self.company.people.people
        if not schedule:
            return
        monday = self.kernel.now.date()
        sales_ahead = [sum(qty * self.products[p].price for p, qty in wanted.items()) for _, wanted in schedule]
        on_order = [
            (recorded + timedelta(days=self.suppliers[supplier].payment_days),
             sum(qty * self.parts[p].price * factor for p, qty in quantities.items()))
            for recorded, supplier, factor, quantities in self.company.books.on_order()
        ]  # fmt: skip
        staff = sum(d.annual_cost * sum(p.department == d.id for p in people) for d in self.enterprise.departments)
        monthly = (staff + self.enterprise.company.other_annual_costs) / 12
        weeks = self.money.forecast(monday, sales_ahead or [0.0], on_order, monthly)
        self.kernel.emit("cash forecast", f"CF-{monday.isoformat()}", "finance", cash=round(self.money.cash, 2),
                         weeks=weeks, lowest=self.money.lowest_forecast)  # fmt: skip

    def investments(self):
        """Equipment in the year's plan is bought in its month, paid a month later."""
        kernel = self.kernel
        waiting = []
        for year, month, _ in months(START):
            day = working_day_from(date(year, month, 8))
            yield kernel.until(kernel.moment(day, 12))
            waiting += [i for i in self.enterprise.finance.investments if i.month == month]
            for item in list(waiting):
                if self.company.policy.defer_investments and self.money.lowest_forecast < 0:
                    kernel.emit("investment postponed", kernel.next_id("INV"), "finance", name=item.name)
                    continue
                waiting.remove(item)
                case = kernel.next_id("INV")
                self.money.buy(item)
                kernel.emit("investment made", case, "finance", name=item.name, account=item.account,
                            amount=item.cost)  # fmt: skip
                paid = working_day_from(kernel.now.date() + timedelta(days=30))
                kernel.later(kernel.moment(paid, 11), lambda c=case, a=item.cost: kernel.emit(
                    "investment paid", c, "finance", amount=a))  # fmt: skip

    # Month end and taxes

    def stock_value(self) -> float:
        """Parts and finished goods at material cost, EUR."""
        plant = self.company.plant
        parts = sum(qty * self.parts[p].price for p, qty in plant.part_stock.items())
        finished = sum(
            qty * economics.material_cost(self.enterprise, self.products[p]) for p, qty in plant.finished.items()
        )
        return parts + finished

    def vat_returns(self):
        """Each month's VAT is declared and paid by the 25th of the next one. An excess of input VAT carries over."""
        kernel = self.kernel
        carried = 0.0
        for year, month, following in months(START):
            yield kernel.until(kernel.moment(working_day_from(following.replace(day=25)), 9))
            case = f"VAT-{year}-{month:02d}"
            output, paid_on_purchases = self.output_vat[year, month], self.input_vat[year, month]
            net = output - paid_on_purchases - carried
            carried = max(0.0, -net)
            kernel.emit("vat return filed", case, "finance", year=year, month=month, output=output,
                        input=paid_on_purchases)  # fmt: skip
            if net > 0:
                kernel.later(
                    kernel.now + timedelta(minutes=kernel.chance["timing"].randrange(30, 180)),
                    lambda c=case, a=net: kernel.emit("vat paid", c, "finance", amount=a),
                )

    def cit_advances(self):
        """Income tax on the year's profit so far, less what was advanced, is due on the 20th of the next month."""
        kernel = self.kernel
        advanced = 0.0
        for year, month, following in months(START):
            yield kernel.until(kernel.moment(working_day_from(following.replace(day=20)), 9))
            case = f"CIT-{year}-{month:02d}"
            if month == 1:
                advanced = 0.0
            so_far = sum(self.profit[year, m] for m in range(1, month + 1))
            amount = max(0.0, so_far * CIT_RATE - advanced)
            advanced += amount
            kernel.emit("income tax advance declared", case, "finance", year=year, month=month, amount=amount)
            if amount:
                kernel.later(
                    kernel.now + timedelta(minutes=kernel.chance["timing"].randrange(30, 180)),
                    lambda c=case, a=amount: kernel.emit("income tax paid", c, "finance", amount=a),
                )

    def _close_month(self, year: int, month: int) -> None:
        """Set the month's results beside the budget."""
        budget = Counter()
        rate = rates.rate_for(START + timedelta(days=1), self.published_rates)
        for _, account, values in self.money.budget(self.company.season, rate):
            item = {"7": "revenue"}.get(account[0]) if account != "710" else "materials"
            item = item or {"405": "personnel", "406": "personnel", "400": "depreciation"}.get(account, "overheads")
            budget[item] += values[month - 1]
        items = ("revenue", "materials", "personnel", "overheads", "depreciation", "interest")
        self.kernel.emit("month closed", f"CLOSE-{year}-{month:02d}", "finance", year=year, month=month,
                         actual={k: round(self.money.actual[year, month, k], 2) for k in items},
                         budget={k: round(budget[k], 2) for k in items}, cash=round(self.money.cash, 2))  # fmt: skip

    def month_end(self):
        """Payroll and overheads are booked on the last working day and paid on their statutory days."""
        kernel, people = self.kernel, self.company.people
        other = self.enterprise.company.other_annual_costs / 12
        for year, month, following in months(START):
            last = following - timedelta(days=1)
            while not is_working_day(last):
                last -= timedelta(days=1)
            yield kernel.until(kernel.moment(last, 16))
            case = f"MONTH-{year}-{month:02d}"
            depreciation = self.money.depreciate()
            kernel.emit("depreciation posted", f"DEP-{year}-{month:02d}", "finance", amounts={"070": depreciation})
            self.money.accrue(last)
            interest = round(self.money.interest, 2)
            if interest:
                kernel.emit("interest charged", f"INT-{year}-{month:02d}", "finance", amount=interest)
            rate = rates.rate_for(last, self.published_rates)
            departments = {}
            for d in self.enterprise.departments:
                count = sum(p.department == d.id for p in people.people)
                cost = count * d.annual_cost / 12 + self.overtime_due.pop(d.id, 0.0)
                departments[d.name] = payroll(cost, max(1, count), rate)
            recruiting, self.recruiting_due = self.recruiting_due, 0.0
            costs = {"departments": departments, "other": other + recruiting, "penalties": round(self.penalties_due, 2),
                     "claims": round(self.claims_due, 2), "freight": round(self.freight_due, 2)}  # fmt: skip
            self.penalties_due = self.claims_due = self.freight_due = 0.0
            employed = sum(d["gross"] + d["employer"] for d in departments.values())
            self.profit[year, month] -= (
                employed + costs["other"] + costs["penalties"] + costs["claims"] + costs["freight"]
            )
            self.profit[year, month] -= depreciation + interest
            kernel.emit("monthly costs booked", case, "finance", costs=costs, stock_eur=self.stock_value())
            self._close_month(year, month)
            owed = {key: sum(d[key] for d in departments.values()) for key in ("net", "zus", "pit")}
            for activity, day, amount in [
                (
                    "salaries and overheads paid",
                    10,
                    owed["net"] + costs["other"] + costs["penalties"] + costs["claims"] + costs["freight"],
                ),
                ("social insurance paid", 15, owed["zus"]),
                ("payroll tax paid", 20, owed["pit"]),
            ]:
                moment = kernel.moment(working_day_from(following.replace(day=day)), 10)
                kernel.later(moment, lambda a=activity, c=case, v=amount: kernel.emit(a, c, "finance", amount=v))
