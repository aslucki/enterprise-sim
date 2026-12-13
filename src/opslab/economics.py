"""Steady-state figures implied by the enterprise definition, before any variability is simulated."""

from collections import Counter

from opslab.profile import Enterprise, Product


def demand(enterprise: Enterprise) -> Counter:
    total = Counter()
    for customer in enterprise.customers:
        total.update(customer.demand)
    return total


def revenue_by_segment(enterprise: Enterprise) -> dict[str, float]:
    prices = {p.id: p.price for p in enterprise.products}
    revenue = Counter()
    for customer in enterprise.customers:
        revenue[customer.segment] += sum(prices[p] * units for p, units in customer.demand.items())
    return dict(revenue)


def material_cost(enterprise: Enterprise, product: Product) -> float:
    prices = {p.id: p.price for p in enterprise.parts}
    return sum(prices[part] * quantity for part, quantity in product.bom.items())


def line_utilization(enterprise: Enterprise) -> dict[str, float]:
    company = enterprise.company
    units = demand(enterprise)
    result = {}
    for line in enterprise.lines:
        available = company.working_days_per_year * line.shifts * company.hours_per_shift
        ideal = sum(units[p.id] * p.cycle_time for p in enterprise.products if p.line == line.id) / 3600
        result[line.id] = ideal / line.oee / available
    return result


def income_statement(enterprise: Enterprise) -> dict[str, float]:
    units = demand(enterprise)
    revenue = sum(revenue_by_segment(enterprise).values())
    materials = sum(units[p.id] * material_cost(enterprise, p) for p in enterprise.products)
    personnel = sum(d.headcount * d.annual_cost for d in enterprise.departments)
    other = enterprise.company.other_annual_costs
    return {
        "revenue": revenue,
        "materials": materials,
        "personnel": personnel,
        "other": other,
        "operating_profit": revenue - materials - personnel - other,
    }
