"""What goes wrong in a run, and the rules the company follows. Experiments change these."""

from datetime import date
from pathlib import Path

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


class Outage(Record):
    supplier: str
    start: date = Field(alias="from")
    end: date = Field(alias="to")


class Supply(Record):
    late_deliveries: bool = False
    delay_share: tuple[float, float] = (0.1, 0.4)
    outages: list[Outage] = []


class Production(Record):
    hours_between_breakdowns: float = 0  # running hours per line when serviced on time; 0 means no breakdowns
    repair_hours: float = 3
    major_repair_probability: float = 0
    major_repair_hours: float = 20
    scrap_rate: float = 0  # units the line itself gets wrong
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


class Payments(Record):
    late_probability: float = 0
    late_days: tuple[int, int] = (5, 30)


class Penalties(Record):
    oem_per_day: float = 0
    oem_cap: float = 0
    claim: dict[str, float] = {}  # EUR per customer complaint, by segment


class Policy(Record):
    finished_safety_days: dict[str, float] = {"oem": 4, "b2b": 0, "own": 10}
    part_safety_days: float = 10
    purchase_review_days: float = 5
    service_interval_factor: float = 1.0  # above 1 postpones preventive maintenance
    incoming_detection: float = 0.8  # chance that incoming inspection notices a defective lot
    final_detection: float = 0.997  # share of bad units stopped at end of line
    corrective_actions: bool = True
    quality_engineers: int = 3  # corrective actions worked on at once; others wait
    action_days: tuple[int, int] = (7, 25)
    action_success: float = 0.7  # chance that an action finds and removes a cause that is there
    containment_detection: float = 0.98  # incoming inspection of a supplier while an action on it is open


class Scenario(Record):
    name: str = "calm"
    demand: Demand = Demand()
    supply: Supply = Supply()
    production: Production = Production()
    quality: Quality = Quality()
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
