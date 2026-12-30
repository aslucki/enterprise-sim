"""What goes wrong in a run, and the rules the company follows. Experiments change these.

`policy` belongs to the company; every other section describes the world (docs/adr/0001-world-and-company.md).
"""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from opslab.profile import Record

SCENARIOS = Path(__file__).resolve().parents[3] / "scenarios"


class Demand(Record):
    spread: float = 0.15
    season: list[float] = Field(default=[1.0] * 12, min_length=12, max_length=12)
    rush_probability: float = 0
    rush_extra: float = 0
    rush_lead_days: int = 3
    level_drift: float = 0  # weekly step of each product's demand level
    forecast_error: float = 0  # of the OEM's schedule one week ahead; grows with the square root of the weeks


class Sales(Record):
    quoted_share: float = 0.3  # of B2B demand that is not contracted and has to be won quotation by quotation
    enquiries_per_month: float = 2  # per B2B customer and product
    competitor_drift: float = 0  # monthly step of competitors' prices around ours
    own_price_elasticity: float = 2  # how much own-product sales follow competitors' prices
    # What contracted customers ask off their price once a year. What is refused partly goes to a competitor.
    price_reduction: dict[str, tuple[float, float]] = {}  # by segment
    volume_sensitivity: float = 3  # share of the volume lost for each share of price refused
    order_chase_days: int = 3  # days a customer waits for its order to show before it writes again
    order_error_noticed: float = 0.7  # chance that a customer sees a confirmation differs from what it ordered


class Outage(Record):
    supplier: str
    start: date = Field(alias="from")
    end: date = Field(alias="to")


class Supply(Record):
    late_deliveries: bool = False
    delay_share: tuple[float, float] = (0.1, 0.4)
    outages: list[Outage] = []
    short_deliveries: float = 0  # chance that part of a delivery is missing and follows later
    short_share: tuple[float, float] = (0.1, 0.4)
    short_days: tuple[int, int] = (5, 15)
    credit_hold: bool = False  # a supplier owed money past its date holds its deliveries


class Production(Record):
    hours_between_breakdowns: float = 0  # running hours per line when serviced on time; 0 means no breakdowns
    repair_hours: float = 3
    major_repair_probability: float = 0
    major_repair_hours: float = 20
    scrap_rate: float = 0  # units the line itself gets wrong
    pace_spread: float = 0  # how much the time a work order takes varies
    warehouse_days: float = 0  # room for finished goods, in days of each product's planned demand; 0 for no limit
    changeover_hours: float = 0  # line time lost when it goes over to another product
    use_measurements: bool = False  # take speed losses of measured lines from factory/<line>/measurement.json
    performance: dict[str, float] = {}  # by line, in place of the measured or assumed speed losses


class Quality(Record):
    defective_lot_probability: float = 0  # per part and delivery
    defective_share: tuple[float, float] = (0.03, 0.2)  # of such a lot
    # Causes that stay until something removes them: a station that drifts, a supplier whose process went wrong.
    line_problems: float = 0  # per line and year
    line_problem_scrap: tuple[float, float] = (0.02, 0.06)  # extra share of units scrapped meanwhile
    supplier_problems: float = 0  # per supplier and year
    supplier_problem_lots: float = 0.5  # chance that a lot is defective meanwhile
    problem_days: tuple[int, int] = (30, 150)  # how long one lasts if nobody finds it
    latent_share: float = 0  # of line problems: the end-of-line test does not see what they spoil


class StockErrors(Record):
    """Why the records of parts may differ from the shelves."""

    loss_rate: float = 0  # parts that disappear, as a share of those used
    loss_recorded: bool = False
    booking_errors: float = 0  # share of receipts booked with a wrong quantity
    booking_error_size: tuple[float, float] = (0.1, 0.5)  # of the quantity received, either way


class Payments(Record):
    late_probability: float = 0
    late_days: tuple[int, int] = (5, 30)


class Penalties(Record):
    oem_per_day: float = 0
    oem_cap: float = 0
    claim: dict[str, float] = {}  # EUR per customer complaint, by segment


class Staffing(Record):
    sick_rate: float = 0  # share of people off sick on average
    sick_season: list[float] = Field(default=[1.0] * 12, min_length=12, max_length=12)
    holidays: list[float] = Field(default=[0.0] * 12, min_length=12, max_length=12)  # share on leave, by month
    absence_spread: float = 0  # week to week
    turnover: dict[str, float] = {}  # share leaving in a year, by department; "other" for the rest
    recruit_days: tuple[int, int] = (30, 90)  # from someone leaving to the successor starting
    training_days: int = 30
    training_productivity: float = 0.6
    recruitment_cost: float = 0.15  # of a year's cost of the post


class Money(Record):
    opening_cash: float | None = None  # in place of the company's
    overdraft_limit: float | None = None


class Policy(Record):
    defer_investments: bool = True  # put off a purchase while the cash forecast goes below zero
    overtime_limit: float = 0.08  # extra time people can be asked to work, as a share of their normal hours
    extra_operators: float = 0  # hired above the establishment, as a share of the direct operators
    planning: Literal["forecast", "average"] = "forecast"  # what purchasing expects to need
    mail_per_day: int = 20  # supplier messages the buyer gets through in a day
    mail_late: float = 0.1  # share of messages left for some days
    mail_late_days: tuple[int, int] = (1, 4)  # working days
    mail_overlooked: float = 0.03  # share read and then forgotten: the order is never updated
    order_late: float = 0.1  # share of customer orders left in the mailbox for some days before they are entered
    order_late_days: tuple[int, int] = (1, 3)  # working days
    order_overlooked: float = 0.03  # share never entered until the customer asks
    chase_after_days: int = 3  # working days past the date on the order before asking the supplier; 0 for never
    expedite: bool = False  # pay for faster transport when a part is about to run out
    second_source: bool = True  # buy from the dearer second supplier when the first would be too late
    second_source_notice_days: int = 5  # working days before the second supplier's lead time at which to order there
    second_source_cover_days: int = 20  # the longest gap one order to the second supplier bridges
    oem_reserve_days: float = 0  # parts other products may not use: the OEM's need over so many working days
    quote_price: float = 1.0  # quoted price against the list price
    quote_days: tuple[int, int] = (2, 8)  # working days to answer an enquiry
    promise_from_demand: bool = False  # quote a date from all the line has to make and the parts, not its backlog alone
    price_concession: float = 0.5  # share of a requested price reduction that is granted
    finished_safety_days: dict[str, float] = {"oem": 6, "b2b": 0, "own": 15}
    part_safety_days: float = 10
    part_safety_days_by_part: dict[str, float] = {}  # in place of part_safety_days
    purchase_review_days: float = 5
    release_ahead_days: float = 0  # expected demand of so many working days made beyond open orders and safety stock
    level_weeks: int = 0  # weeks ahead whose load on a line is checked against its time, to build early; 0 for never
    level_load: float = 0.85  # share of a line's time that such planning counts on
    release_within_parts: bool = False  # cut a work order to what the parts in stock allow
    sequence_by_cover: bool = False  # among orders nobody waits for, make what runs out soonest first
    service_interval_factor: float = 1.0  # above 1 postpones preventive maintenance
    order_mistyped: float = 0.01  # share of customer orders typed into the order book with a mistake
    order_mistake_kinds: tuple[str, ...] = ()  # of the mistakes made, only these; empty for every kind
    draft_error_caught: float = 0.8  # chance that the clerk sees a draft order differs from what was asked
    draft_passed_over: float = 0.1  # share of drafts prepared for them that a planner leaves until the next review
    incoming_detection: float = 0.8  # chance that incoming inspection notices a defective lot
    final_detection: float = 0.997  # share of bad units stopped at end of line
    corrective_actions: bool = True
    lot_days: float = 1.0  # the most one work order holds, in days of its line's time
    fixed_lots: bool = False  # a work order is always `lot_days` of line time, however little is wanted
    count_every_days: int = 0  # working days between stock counts of all parts; 0 for never
    quality_engineers: int = 3  # corrective actions worked on at once; others wait
    action_days: tuple[int, int] = (7, 25)
    action_success: float = 0.7  # chance that an action finds and removes a cause that is there
    containment_detection: float = 0.98  # incoming inspection of a supplier while an action on it is open


class Scenario(Record):
    name: str = "calm"
    demand: Demand = Demand()
    staff: Staffing = Staffing()
    finance: Money = Money()
    sales: Sales = Sales()
    supply: Supply = Supply()
    production: Production = Production()
    quality: Quality = Quality()
    stock: StockErrors = StockErrors()
    payments: Payments = Payments()
    penalties: Penalties = Penalties()
    policy: Policy = Policy()


def _merge(base: dict, change: dict) -> dict:
    merged = dict(base)
    for key, value in change.items():
        both = isinstance(value, dict) and isinstance(merged.get(key), dict)
        merged[key] = _merge(merged[key], value) if both else value
    return merged


def _read(name: str, folder: Path) -> dict:
    data = yaml.safe_load((folder / f"{name}.yaml").read_text()) or {}
    parent = data.pop("extends", None)
    return _merge(_read(parent, folder), data) if parent else data


def load_scenario(name: str, folder: Path = SCENARIOS) -> Scenario:
    if not (folder / f"{name}.yaml").exists():
        known = ", ".join(sorted(p.stem for p in folder.glob("*.yaml")))
        raise ValueError(f"unknown scenario {name!r}; there are: {known}")
    return Scenario.model_validate(_read(name, folder) | {"name": name})
