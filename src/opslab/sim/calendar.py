"""Polish working days and the plant's shift pattern."""

from datetime import date, datetime, time, timedelta
from functools import cache

FIXED_HOLIDAYS = [(1, 1), (1, 6), (5, 1), (5, 3), (8, 15), (11, 1), (11, 11), (12, 24), (12, 25), (12, 26)]
FIRST_SHIFT = time(6)
SHIFT_SPACING = timedelta(hours=8)


def easter(year: int) -> date:
    """Gregorian computus (anonymous algorithm)."""
    a, (b, c) = year % 19, divmod(year, 100)
    d, e = divmod(b, 4)
    h = (19 * a + b - d - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    i, k = divmod(c, 4)
    weekday = (32 + 2 * e + 2 * i - h - k) % 7
    month, day = divmod(h + weekday - 7 * ((a + 11 * h + 22 * weekday) // 451) + 114, 31)
    return date(year, month, day + 1)


@cache
def holidays(year: int) -> frozenset[date]:
    # Easter Sunday and Monday, Pentecost and Corpus Christi move with Easter.
    moving = {easter(year) + timedelta(days=days) for days in (0, 1, 49, 60)}
    return frozenset(moving | {date(year, month, day) for month, day in FIXED_HOLIDAYS})


def is_working_day(day: date) -> bool:
    return day.weekday() < 5 and day not in holidays(day.year)


def months(first: date):
    """(year, month, first day of the following month), from the month of `first` without end."""
    year, month = first.year, first.month
    while True:
        following = date(year + month // 12, month % 12 + 1, 1)
        yield year, month, following
        year, month = following.year, following.month


def working_day_from(day: date) -> date:
    """`day` itself if it is a working day, otherwise the next one."""
    while not is_working_day(day):
        day += timedelta(days=1)
    return day


def schedule(start: datetime, minutes: float, shifts: int, hours_per_shift: float) -> list[tuple[datetime, datetime]]:
    """Place `minutes` of work into the shifts from `start` on. A night shift belongs to the day it starts."""
    remaining = timedelta(seconds=round(minutes * 60))
    length = timedelta(hours=hours_per_shift)
    day = start.date() - timedelta(days=1)
    segments = []
    while remaining > timedelta():
        if is_working_day(day):
            for shift in range(shifts):
                begin = datetime.combine(day, FIRST_SHIFT) + shift * SHIFT_SPACING
                begin, end = max(begin, start), begin + length
                if begin >= end or not remaining:
                    continue
                end = min(end, begin + remaining)
                segments.append((begin, end))
                remaining -= end - begin
        day += timedelta(days=1)
    return segments


def working_days_between(first: date, last: date) -> int:
    return sum(is_working_day(first + timedelta(days=i)) for i in range(1, (last - first).days + 1))
