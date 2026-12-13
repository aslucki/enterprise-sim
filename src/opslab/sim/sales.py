"""The market: what competitors charge, and whether a customer takes a quotation."""

import math
import random
from datetime import date

from opslab.sim.calendar import months

BASE_WIN_RATE = 0.35  # of quotations at the market price, on the wanted date, from a reliable supplier
PRICE_SENSITIVITY = 8.0  # 5% above the market loses about a third of the wins
LATE_SENSITIVITY = 0.08  # per day promised later than wanted
RECORD_SENSITIVITY = 1.5  # per share of deliveries late beyond what customers put up with
ACCEPTED_ON_TIME = 0.95
SLOW_QUOTE_DAYS = 5
SLOW_SENSITIVITY = 0.04  # per working day beyond that


def market_prices(seed: int, product: str, drift: float, start: date, count: int = 36) -> dict[tuple[int, int], float]:
    """Competitors' price of a product against our list price, month by month.

    Drawn beforehand, so that every pricing rule meets the same market.
    """
    chance = random.Random(f"{seed}-market-{product}")
    level, prices = chance.gauss(0, drift), {}
    for _, (year, month, _) in zip(range(count), months(start), strict=False):
        prices[year, month] = 1 + level
        level = 0.85 * level + chance.gauss(0, drift)
    return prices


def chances(price_ratio: float, days_late: float, on_time: float, quote_days: int) -> dict[str, float]:
    """How each side of an offer changes the chance of winning it: 1 is neutral, lower speaks against it."""
    return {
        "price": math.exp(-PRICE_SENSITIVITY * (price_ratio - 1)),
        "lead time": math.exp(-LATE_SENSITIVITY * max(0.0, days_late)),
        "delivery record": max(0.2, 1 - RECORD_SENSITIVITY * max(0.0, ACCEPTED_ON_TIME - on_time)),
        "slow quotation": math.exp(-SLOW_SENSITIVITY * max(0, quote_days - SLOW_QUOTE_DAYS)),
    }


def outcome(factors: dict[str, float], luck: float) -> str:
    """Empty for a won quotation, else why it was lost. `luck` is a number drawn between 0 and 1."""
    if luck < min(0.95, BASE_WIN_RATE * math.prod(factors.values())):
        return ""
    reason, worst = min(factors.items(), key=lambda item: item[1])
    # A small disadvantage is not what a customer would name.
    return reason if worst < 0.9 else "competitor preferred"
