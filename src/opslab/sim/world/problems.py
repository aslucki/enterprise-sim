"""Causes of defects that stay until they are removed: a station that drifts, a supplier's process gone wrong."""

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


@dataclass
class Problem:
    since: datetime
    until: datetime  # when it would go away by itself
    share: float  # line: extra scrap; supplier: chance that a lot is defective
    station: str = ""
    removed: bool = False
    latent: bool = False  # what it spoils passes the end-of-line test


def history(seed: int, target: str, per_year: float, share: tuple[float, float], days: tuple[int, int], start: date,
            stations: tuple[str, ...] = ("",)) -> list[Problem]:  # fmt: skip
    """The problems one line or supplier will have over three years.

    They are drawn beforehand, from a stream of their own, so that what the company does about them cannot change
    which ones arise: runs with different rules meet the same trouble.
    """
    chance = random.Random(f"{seed}-problems-{target}")
    moment, problems = datetime.combine(start, time()), []
    while per_year:
        moment += timedelta(days=chance.expovariate(per_year / 365))
        if moment.year > start.year + 2:
            break
        lasts = timedelta(days=chance.randint(*days))
        problems.append(Problem(moment, moment + lasts, chance.uniform(*share), chance.choice(stations)))
    return problems


def active(problems: list[Problem], now: datetime) -> Problem | None:
    return next((p for p in problems if p.since <= now < p.until and not p.removed), None)
