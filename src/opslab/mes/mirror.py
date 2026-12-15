"""Repeat a line's production in OpenMES as the simulation books it in ERPNext.

OpenMES is told what was made and when, but decides nothing: the simulator stays the only writer to ERPNext.
OpenMES takes the time from its own clock, which is set to each event's moment (see clock.mes_to).
"""

import warnings
from datetime import datetime

import httpx

from opslab import clock
from opslab.mes import sync
from opslab.mes.client import Mes, MesError
from opslab.mes.report import report
from opslab.profile import Enterprise

LINES = ("L2",)


class Mirror:
    def __init__(self, enterprise: Enterprise):
        self.enterprise = enterprise
        self.mes: Mes | None = None
        self.failed = False

    def __call__(self, event, order: str | None) -> None:
        """`order` is the work order's name in ERPNext. OpenMES only follows: when it cannot, it is left behind rather
        than stopping the books halfway through an event."""
        if self.failed or event.actor not in LINES or event.activity not in ACTIVITIES or order is None:
            return
        try:
            self._follow(event, order)
        except (MesError, httpx.HTTPError) as error:
            self.failed = True
            warnings.warn(f"OpenMES stopped following at {event.time:%Y-%m-%d %H:%M}: {error}", stacklevel=2)

    def _follow(self, event, order: str) -> None:
        if not (mes := self._start(event.time)):
            return
        data = event.data
        line = next(line for line in self.enterprise.lines if line.id == event.actor)
        # An order made before OpenMES was part of the run is not there yet; an import leaves a known one alone.
        sync.check(mes.erp_import("work-orders", {"strategy": "skip_existing", "orders": [_order(order, event, line)]}))
        if event.activity == "production started":
            return
        booked = (
            data.get("booked", {"qty": 0, "scrap": 0})
            if event.activity == "production finished"
            else {"qty": 0, "scrap": 0}
        )
        qty, scrap = data["qty"] - booked["qty"], data["scrap"] - booked["scrap"]
        begun = data["segments"][0][0] if data["segments"] else event.time
        report(
            mes,
            order,
            qty - scrap,
            scrap,
            at=lambda part: clock.mes_to(begun + (event.time - begun) * part),
            complete=event.activity == "production finished",
        )

    def _start(self, moment: datetime) -> Mes | None:
        if self.mes is None:
            if not clock.mes_to(moment):
                return None  # OpenMES is not running
            self.mes = Mes()
            for line in self.enterprise.lines:
                if line.id in LINES:
                    sync.load_line(self.mes, self.enterprise, line)
        clock.mes_to(moment)
        return self.mes

    def finish(self, to: datetime | None) -> None:
        """Leave OpenMES at the moment the run has reached, or on the real time."""
        if self.mes is None:
            return
        if to:
            clock.mes_to(to)
        else:
            clock.mes_real()


ACTIVITIES = ("production started", "production reported", "production finished")


def _order(name: str, event, line) -> dict:
    return {
        "order_no": name,
        "line_code": line.id,
        "product_type_code": event.data["product"],
        "planned_qty": event.data["qty"],
        "priority": 50,
        "external_system": "erpnext",
        "external_ref": name,
    }
