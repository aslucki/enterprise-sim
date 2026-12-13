from datetime import date

import pytest

from opslab.rates import load, rate_for

# Friday, then Monday.
PUBLISHED = {date(2026, 3, 6): 4.20, date(2026, 3, 9): 4.30}


@pytest.mark.parametrize(
    ("day", "rate"),
    [(date(2026, 3, 7), 4.20), (date(2026, 3, 9), 4.20), (date(2026, 3, 10), 4.30)],
)
def test_rate_is_the_last_one_published_before_the_day(day, rate):
    assert rate_for(day, PUBLISHED) == rate


@pytest.mark.parametrize("day", [date(2026, 3, 6), date(2026, 3, 11)])
def test_day_outside_the_stored_rates_is_refused(day):
    with pytest.raises(ValueError):
        rate_for(day, PUBLISHED)


def test_stored_rates_cover_the_start_of_the_fiscal_year():
    assert 3 < rate_for(date(2026, 1, 1), load()) < 6


def test_after_a_friday_publication_the_weekend_and_monday_are_covered():
    published = {date(2026, 3, 6): 4.20}
    assert rate_for(date(2026, 3, 9), published) == 4.20
    with pytest.raises(ValueError):
        rate_for(date(2026, 3, 10), published)
