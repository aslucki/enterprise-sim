"""The company's planning rules. Experiments are meant to replace these."""

from math import ceil

# Working days of forecast demand kept as finished goods. B2B products are made to order.
FINISHED_SAFETY_DAYS = {"oem": 4, "b2b": 0, "own": 10}
PART_SAFETY_DAYS = 10
PURCHASE_REVIEW_DAYS = 5
PURCHASE_LOT = 500
PRODUCTION_LOT = 100
PRIORITY = {"oem": 0, "b2b": 1, "own": 2}


def production_quantity(open_orders: float, safety: float, stock: float, scheduled: float, max_lot: float) -> int:
    """The next lot to release, or 0. Lots are capped at a day of line time so that products can interleave."""
    shortfall = open_orders + safety - stock - scheduled
    if shortfall <= 0:
        return 0
    lot = min(ceil(shortfall / PRODUCTION_LOT) * PRODUCTION_LOT, max(PRODUCTION_LOT, int(max_lot)))
    # Without a waiting order, a very small top-up of safety stock is not worth a work order.
    return 0 if lot < 0.2 * max_lot and open_orders <= stock + scheduled else lot


def part_target(daily_use: float, lead_time_days: int) -> float:
    """Stock on hand plus on order that covers the lead time, one review period and the safety days."""
    return daily_use * (lead_time_days * 5 / 7 + PURCHASE_REVIEW_DAYS + PART_SAFETY_DAYS)


def purchase_quantity(target: float, on_hand: float, on_order: float, reserved: float) -> int:
    shortfall = target - (on_hand + on_order - reserved)
    return ceil(shortfall / PURCHASE_LOT) * PURCHASE_LOT if shortfall > 0 else 0
