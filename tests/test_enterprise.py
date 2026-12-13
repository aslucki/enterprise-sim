import pytest
from pydantic import ValidationError

from opslab import economics
from opslab.profile import Enterprise, load


@pytest.fixture(scope="module")
def enterprise():
    return load()


def test_revenue_and_mix_match_targets(enterprise):
    targets = enterprise.company.targets
    revenue = economics.revenue_by_segment(enterprise)
    total = sum(revenue.values())
    assert total == pytest.approx(targets.annual_revenue, rel=0.02)
    for segment, share in targets.revenue_mix.items():
        assert revenue[segment] / total == pytest.approx(share, abs=0.01)


def test_headcount(enterprise):
    total = sum(d.headcount for d in enterprise.departments)
    assert total == pytest.approx(enterprise.company.targets.headcount, abs=10)


def test_more_operators_are_employed_than_the_lines_have_positions(enterprise):
    operators = sum(d.direct_operators for d in enterprise.departments)
    positions = sum(line.crew * line.shifts for line in enterprise.lines)
    assert 1.05 * positions <= operators <= 1.2 * positions


def test_lines_are_tight_but_feasible(enterprise):
    # Below this range capacity never binds; above it no schedule can recover from a disruption.
    for line, utilization in economics.line_utilization(enterprise).items():
        assert 0.75 < utilization < 0.95, line


def test_company_is_modestly_profitable(enterprise):
    statement = economics.income_statement(enterprise)
    assert 0.03 < statement["operating_profit"] / statement["revenue"] < 0.12


def test_unknown_part_is_rejected(enterprise):
    data = enterprise.model_dump()
    data["products"][0]["bom"] = {"no-such-part": 1}
    with pytest.raises(ValidationError, match="unknown parts"):
        Enterprise.model_validate(data)
