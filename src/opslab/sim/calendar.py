"""Polish working days and the plant's shift pattern."""

from datetime import date, datetime, time, timedelta

HOLIDAYS = {
    date(2026, month, day)
    for month, day in [(1, 1), (1, 6), (4, 5), (4, 6), (5, 1), (5, 3), (5, 24), (6, 4), (8, 15)]
    + [(11, 1), (11, 11), (12, 24), (12, 25), (12, 26)]
}
FIRST_SHIFT = time(6)
SHIFT_SPACING = timedelta(hours=8)


def is_working_day(day: date) -> bool:
    return day.weekday() < 5 and day not in HOLIDAYS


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
