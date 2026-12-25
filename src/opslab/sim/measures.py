"""Performance by month, computed from the event log alone so that any run can be measured the same way."""

from datetime import date
from math import isnan

from opslab.profile import Enterprise
from opslab.sim.kernel import START
from opslab.sim.taxes import CIT_RATE

SEGMENTS = ("oem", "b2b", "own")


def measure(enterprise: Enterprise, events: list, until: date, since: date | None = None) -> dict[str, float]:
    """Measures over the days `since` to `until`. Events are the world's Event objects."""
    since = since or START
    segment = {c.id: c.segment for c in enterprise.customers}
    listed = {p.id: p.price for p in enterprise.products}
    due: dict[str, tuple[str, date]] = {}
    shipped: dict[str, date] = {}
    total = dict.fromkeys(
        [
            "revenue",
            "materials",
            "fixed_costs",
            "penalties",
            "claims",
            "complaints",
            "nonconformities",
            "actions",
            "causes_removed",
            "rejected",
            "produced",
            "scrapped",
            "breakdown_hours",
            "maintenance_hours",
        ]
        + ["waiting_hours", "late_deliveries", "cash", "quotations", "won", "lost", "list_value"]
        + ["expedited", "second_orders", "urgency_cost", "short_deliveries", "freight"]
        + ["leavers", "hires", "overtime", "weeks", "filled", "lines_cover"]
        + ["depreciation", "interest", "postponed", "against_budget"],
        0.0,
    )
    stock, days_late = [], []
    lowest = float("inf")
    for event in events:
        day, data = event.time.date(), event.data
        if day > until:
            break
        inside = day >= since
        match event.activity:
            case "opening balances":
                total["cash"] += data["cash_eur"]
            case "sales order received":
                due[event.case] = (segment[data["customer"]], data["due"])
                if inside and "quotation" in data:
                    total["won"] += 1
            case "quotation sent" if inside:
                total["quotations"] += 1
            case "quotation lost" if inside:
                total["lost"] += 1
            case "goods shipped":
                complete = data.get("complete", True)
                if complete:  # an order is delivered when the customer has all of it
                    shipped[event.case] = day
                if inside:
                    total["revenue"] += data["value"]
                    total["list_value"] += data.get("accepted", data["qty"]) * listed[data["product"]]
                    total["materials"] += data["material_cost"]
                    if complete and data["days_late"]:
                        days_late.append(data["days_late"])
            case "delivery expedited" if inside:
                total["expedited"] += 1
                total["urgency_cost"] += data["cost"]
            case "purchase order sent" if inside and "premium" in data:
                total["second_orders"] += 1
                total["urgency_cost"] += data["premium"]
                total["materials"] += data["premium"]
            case "employee left" if inside:
                total["leavers"] += 1
            case "employee hired" if inside:
                total["hires"] += 1
            case "staffing" if inside:
                total["weeks"] += 1
                total["overtime"] += data["overtime_eur"]
                total["filled"] += data["filled"]["manufacturing"]
                total["lines_cover"] += data["cover"]["manufacturing"]
            case "goods received" if inside:
                total["short_deliveries"] += bool(data.get("more"))
                total["late_deliveries"] += bool(data["days_late"])
                total["rejected"] += sum(data["rejected"].values())
            case "complaint received" if inside:
                total["complaints"] += 1
            case "nonconformity opened" if inside:
                total["nonconformities"] += 1
            case "corrective action closed" if inside:
                total["actions"] += 1
                total["causes_removed"] += data["result"] == "cause removed"
            case "production finished" if inside:
                total["produced"] += data["qty"]
                total["scrapped"] += data["scrap"]
                unit = next(p for p in enterprise.products if p.id == data["product"])
                prices = {p.id: p.price for p in enterprise.parts}
                total["materials"] += data["scrap"] * sum(prices[k] * q for k, q in unit.bom.items())
            case "line repaired" if inside:
                total["breakdown_hours"] += data["hours"]
            case "maintenance finished" if inside:
                total["maintenance_hours"] += data["hours"]
            case "line waited for parts" if inside:
                total["waiting_hours"] += data["hours"]
            case "customer paid":
                total["cash"] += data["amount"]
            case "depreciation posted" if inside:
                total["depreciation"] += sum(data["amounts"].values())
            case "interest charged":
                total["cash"] -= data["amount"]
                if inside:
                    total["interest"] += data["amount"]
            case "investment paid":
                total["cash"] -= data["amount"]
            case "supplier payment postponed" if inside:
                total["postponed"] += 1
            case "month closed" if inside:
                actual, budget = data["actual"], data["budget"]
                sides = [s["revenue"] - sum(s[k] for k in s if k != "revenue") for s in (actual, budget)]
                total["against_budget"] += sides[0] - sides[1]
            case "supplier paid" | "vat paid":
                total["cash"] -= data["amount"]
            case "salaries and overheads paid" | "social insurance paid" | "payroll tax paid" | "income tax paid":
                total["cash"] -= data["amount"]
            case "monthly costs booked" if inside:
                costs = data["costs"]
                total["fixed_costs"] += (
                    sum(d["gross"] + d["employer"] for d in costs["departments"].values()) + costs["other"]
                )
                total["penalties"] += costs["penalties"]
                total["freight"] += costs["freight"]
                total["claims"] += costs["claims"]
                stock.append(data["stock_eur"])

        lowest = min(lowest, total["cash"]) if inside else lowest
    result = dict(total)
    result["lowest_cash"] = total["cash"] if lowest == float("inf") else lowest
    decided = total["won"] + total["lost"]
    result["win_rate"] = total["won"] / decided if decided else float("nan")
    for key in ("filled", "lines_cover"):
        result[key] = total[key] / total["weeks"] if total["weeks"] else 1.0
    result["price_level"] = total["revenue"] / total["list_value"] if total["list_value"] else float("nan")
    for name in SEGMENTS:
        wanted = [(case, d) for case, (s, d) in due.items() if s == name and since <= d <= until]
        on_time = sum(case in shipped and shipped[case] <= d for case, d in wanted)
        result[f"on_time_{name}"] = on_time / len(wanted) if wanted else 1.0
    result["days_late"] = sum(days_late) / len(days_late) if days_late else 0.0
    # No month has ended yet in the period: there is no figure, which is not the same as no stock.
    result["stock"] = sum(stock) / len(stock) if stock else float("nan")
    # Not booked anywhere: what the stock costs to hold, so that keeping more of it is not free.
    result["holding"] = result["stock"] * enterprise.finance.holding_cost * ((until - since).days + 1) / 365
    result["profit"] = (
        total["revenue"]
        - total["materials"]
        - total["fixed_costs"]
        - total["penalties"]
        - total["claims"]
        - total["freight"]
        - total["depreciation"]
    )
    result["profit_after_holding"] = result["profit"] - result["holding"]
    before_tax = result["profit"] - total["interest"]
    result["net_profit"] = before_tax - CIT_RATE * max(0.0, before_tax)
    return result


# (key, label, format)
ROWS = [
    ("on_time_oem", "OEM orders on time", "{:.0%}"),
    ("on_time_b2b", "B2B orders on time", "{:.0%}"),
    ("on_time_own", "Own-product orders on time", "{:.0%}"),
    ("days_late", "Days late, when late", "{:.1f}"),
    ("revenue", "Revenue, EUR M", "{:.2f}"),
    ("price_level", "Prices against list", "{:.1%}"),
    ("quotations", "Quotations sent", "{:.0f}"),
    ("win_rate", "Quotations won", "{:.0%}"),
    ("penalties", "Late penalties, EUR k", "{:.0f}"),
    ("profit", "Operating profit, EUR M", "{:.2f}"),
    ("holding", "Cost of holding stock, EUR k", "{:.0f}"),
    ("profit_after_holding", "Profit after holding cost, EUR M", "{:.2f}"),
    ("net_profit", "Profit after 19% CIT, EUR M", "{:.2f}"),
    ("against_budget", "Result against budget, EUR M", "{:+.2f}"),
    ("cash", "Cash at the end, EUR M", "{:.2f}"),
    ("lowest_cash", "Lowest cash, EUR M", "{:.2f}"),
    ("interest", "Overdraft interest, EUR k", "{:.0f}"),
    ("postponed", "Supplier payments postponed", "{:.0f}"),
    ("stock", "Average month-end stock, EUR M", "{:.2f}"),
    ("late_deliveries", "Late supplier deliveries", "{:.0f}"),
    ("breakdown_hours", "Breakdown hours", "{:.0f}"),
    ("maintenance_hours", "Preventive maintenance hours", "{:.0f}"),
    ("short_deliveries", "Short deliveries", "{:.0f}"),
    ("expedited", "Deliveries expedited", "{:.0f}"),
    ("second_orders", "Orders to second suppliers", "{:.0f}"),
    ("urgency_cost", "Express and second source, EUR k", "{:.0f}"),
    ("waiting_hours", "Hours waiting for parts", "{:.0f}"),
    ("filled", "Line positions filled", "{:.1%}"),
    ("lines_cover", "with overtime", "{:.1%}"),
    ("overtime", "Overtime cost, EUR k", "{:.0f}"),
    ("leavers", "People who left", "{:.0f}"),
    ("hires", "People hired", "{:.0f}"),
    ("scrapped", "Units scrapped, thousand", "{:.1f}"),
    ("rejected", "Parts rejected on receipt, thousand", "{:.1f}"),
    ("nonconformities", "Nonconformity reports", "{:.0f}"),
    ("complaints", "Customer complaints", "{:.0f}"),
    ("claims", "Complaint costs, EUR k", "{:.0f}"),
    ("actions", "Corrective actions closed", "{:.0f}"),
    ("causes_removed", "of which removed a cause", "{:.0f}"),
]
SCALE = {
    "revenue": 1e-6,
    "holding": 1e-3,
    "profit_after_holding": 1e-6,
    "profit": 1e-6,
    "net_profit": 1e-6,
    "cash": 1e-6,
    "lowest_cash": 1e-6,
    "against_budget": 1e-6,
    "interest": 1e-3,
    "stock": 1e-6,
    "penalties": 1e-3,
    "scrapped": 1e-3,
    "rejected": 1e-3,
    "claims": 1e-3,
    "urgency_cost": 1e-3,
    "overtime": 1e-3,
}


def table(columns: dict[str, dict[str, float]]) -> str:
    """One column per named set of measures."""
    width = max(12, *(len(name) + 2 for name in columns))
    out = [" " * 32 + "".join(f"{name:>{width}}" for name in columns)]
    for key, label, style in ROWS:
        values = (c[key] * SCALE.get(key, 1) for c in columns.values())
        cells = ("-" if isnan(value) else style.format(value) for value in values)
        out.append(f"{label:32}" + "".join(f"{cell:>{width}}" for cell in cells))
    return "\n".join(out)
