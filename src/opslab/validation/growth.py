"""T4: growth eats cash, and a cash shortage comes back as late deliveries."""

from datetime import date, timedelta
from statistics import mean

from opslab import economics
from opslab.validation import common
from opslab.validation.common import Criterion, Result

FLAT = 0.7
MONTHS = (3, 6, 9)  # over which demand grows
FIRST, AMPLE = 3, 30_000_000
SHORT_OF = 1_000_000  # EUR less than flat demand just needs, where cash is scarce
ENDS = [date(2026, m + 1, 1) - timedelta(days=1) for m in range(3, 12)]  # ends of March to November


def _scenario(months: int, size: float, cash: float):
    season = [FLAT + size * min(1.0, max(0, m - FIRST + 1) / months) if months else FLAT for m in range(1, 13)]
    sections = {"demand": {"season": season}, "policy": {"part_safety_days": 10, "defer_investments": False},
                "finance": {"opening_cash": cash}}  # fmt: skip
    if cash < AMPLE:
        sections["finance"]["overdraft_limit"] = 0
    return common.clean(1.0, sections)


def _one(seed: int, months: int, size: float, cash: float) -> dict:
    company = common.enterprise()
    ends = {}

    def look(day, run):
        if day in ENDS:
            sim = run.sim
            money = sim.company.finance.money
            events = run.events
            ends[day] = {
                "cash": money.cash,
                "receivable": sum(a for _, a in money.receivables.values()),
                "payable": sum(a for _, a in money.payables.values()),
                "taxes": sum(e.data["amount"] for e in events if e.activity in ("vat paid", "income tax paid")),
                "stock": sim.company.finance.stock_value(),
                "low": money.cash,
                "events": len(events),
            }

    run = common.daily(_scenario(months, size, cash), seed, look, until=ENDS[-1])
    lowest = cash
    balance = cash
    for e in run.events:
        if e.activity == "opening balances":
            balance = e.data["cash_eur"]
        elif e.activity == "customer paid":
            balance += e.data["amount"]
        elif e.activity in ("supplier paid", "vat paid", "salaries and overheads paid", "social insurance paid",
                            "payroll tax paid", "income tax paid", "investment paid", "interest charged"):  # fmt: skip
            balance -= e.data["amount"]
        lowest = min(lowest, balance)
    for day, figures in ends.items():
        measured = common.measures(run.events, date(2026, 3, 1), day)
        figures["profit"] = measured["profit"] + measured["depreciation"]
        sold = sum(
            e.data["value"]
            for e in run.events
            if e.activity == "goods shipped" and day - timedelta(days=30) < e.time.date() <= day
        )
        bought = sum(
            e.data["amount"]
            for e in run.events
            if e.activity == "supplier invoice booked" and day - timedelta(days=30) < e.time.date() <= day
        )
        figures["sales_day"], figures["bought_day"] = sold / 30, bought / 30
    last = common.measures(run.events, date(2026, 3, 1), ENDS[-1])
    return {
        "ends": ends,
        "lowest": lowest,
        "postponed": sum(e.activity == "supplier payment postponed" for e in run.events),
        "oem": last["on_time_oem"],
        "customer_days": sum(
            c.payment_days * sum(c.demand[p] * _price(company, p) for p in c.demand) for c in company.customers
        )
        / sum(sum(c.demand[p] * _price(company, p) for p in c.demand) for c in company.customers),  # fmt: skip
        "supplier_days": _supplier_days(company),
    }


def _price(company, product: str) -> float:
    return next(p.price for p in company.products if p.id == product)


def _supplier_days(company) -> float:
    demand = economics.demand(company)
    days = {s.id: s.payment_days for s in company.suppliers}
    spend = [
        (p.price * sum(demand[x.id] * x.bom.get(p.id, 0) for x in company.products), days[p.supplier])
        for p in company.parts
    ]
    return sum(v * d for v, d in spend) / sum(v for v, _ in spend)


def _gap(flat: dict, grown: dict) -> tuple[float, float, int]:
    """The largest amount by which growth leaves less cash, what the calculation says it is, and the months in which
    growth has less cash while it has made more profit."""
    cash = {d: flat["ends"][d]["cash"] - grown["ends"][d]["cash"] for d in ENDS}
    worst = max(cash, key=cash.get)
    f, g = flat["ends"][worst], grown["ends"][worst]
    working = (
        (g["sales_day"] - f["sales_day"]) * grown["customer_days"]
        + g["stock"]
        - f["stock"]
        - (g["bought_day"] - f["bought_day"]) * grown["supplier_days"]
    )
    calculated = working - (g["profit"] - f["profit"]) + (g["taxes"] - f["taxes"])
    months = sum(cash[d] > 0 and grown["ends"][d]["profit"] > flat["ends"][d]["profit"] for d in ENDS)
    return cash[worst], calculated, months


def t4(seeds: list[int]) -> Result:
    sizes = (0.3, 0.15, 0.45)
    wanted = [(s, 0, 0.0, AMPLE) for s in seeds]
    wanted += [(s, m, size, AMPLE) for size in sizes for m in MONTHS for s in seeds]
    results = dict(zip(wanted, common.run_all(_one, wanted), strict=True))
    scarce_cash = {s: max(0.0, AMPLE - results[s, 0, 0.0, AMPLE]["lowest"] - SHORT_OF) for s in seeds}
    poor = [(s, m, size, scarce_cash[s]) for m, size in ((0, 0.0), (3, 0.3)) for s in seeds]
    poor_results = dict(zip([p[:3] for p in poor], common.run_all(_one, poor), strict=True))

    def gap(s, m, size=0.3):
        return _gap(results[s, 0, 0.0, AMPLE], results[s, m, size, AMPLE])

    criteria = []
    for m in MONTHS:
        criteria.append(
            Criterion(f"a: growth over {m} months, less cash but more profit for 2 months",
                      [gap(s, m)[2] - 1.5 for s in seeds])
        )  # fmt: skip
    errors = [abs(gap(s, 3)[0] - gap(s, 3)[1]) / abs(gap(s, 3)[0]) if gap(s, 3)[0] > 0 else 1.0 for s in seeds]
    criteria += [
        Criterion("b: the largest gap is within 25% of the calculation", [0.25 - e for e in errors]),
        Criterion("c: faster growth, deeper gap (3 against 6 months)", [gap(s, 3)[0] - gap(s, 6)[0] for s in seeds]),
        Criterion("c: faster growth, deeper gap (6 against 9 months)", [gap(s, 6)[0] - gap(s, 9)[0] for s in seeds]),
        Criterion("d: scarce cash costs 3 points of OEM on time",
                  [results[s, 3, 0.3, AMPLE]["oem"] - poor_results[s, 3, 0.3]["oem"] - 0.03 for s in seeds]),
        Criterion("e: control, no payment postponed with ample cash",
                  [0.5 - max(results[s, m, z, c]["postponed"] for _, m, z, c in wanted if _ == s) for s in seeds]),
        Criterion("value: scarce cash costs OEM deliveries, which the calculation cannot say",
                  [results[s, 3, 0.3, AMPLE]["oem"] - poor_results[s, 3, 0.3]["oem"] for s in seeds]),
    ]  # fmt: skip
    for size in (0.15, 0.45):
        dips = [float(gap(s, 3, size)[0]) for s in seeds]
        criteria.append(Criterion(f"robust, growth x{size / 0.3:g}: less cash for a while", dips))
    rows = [
        [f"{m} months", f"{mean(gap(s, m)[0] for s in seeds) / 1e3:,.0f}",
         f"{mean(gap(s, m)[1] for s in seeds) / 1e3:,.0f}", f"{mean(gap(s, m)[2] for s in seeds):.1f}",
         f"{mean(results[s, m, 0.3, AMPLE]['oem'] for s in seeds):.0%}"]
        for m in MONTHS
    ]  # fmt: skip
    cash_rows = [
        ["ample", f"{mean(results[s, 0, 0.0, AMPLE]['oem'] for s in seeds):.0%}",
         f"{mean(results[s, 3, 0.3, AMPLE]['oem'] for s in seeds):.0%}", "0"],
        ["scarce", f"{mean(poor_results[s, 0, 0.0]['oem'] for s in seeds):.0%}",
         f"{mean(poor_results[s, 3, 0.3]['oem'] for s in seeds):.0%}",
         f"{mean(poor_results[s, 3, 0.3]['postponed'] for s in seeds):.0f}"],
    ]  # fmt: skip
    tables = [
        (
            [
                "Growth over",
                "Largest cash gap, EUR k",
                "Calculated, EUR k",
                "Months with less cash, more profit",
                "OEM on time",
            ],
            rows,
        ),  # fmt: skip
        (["Cash", "OEM on time, flat", "OEM on time, growing", "Payments postponed, growing"], cash_rows),
    ]
    return Result("T4", "Growth and cash", criteria, tables)
