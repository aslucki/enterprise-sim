"""Run a line in 3D as part of the company: what it makes is counted in OpenMES and booked in ERPNext.

For as long as the window is open the line is handed over (see sim/handover.py). Every few minutes, and when the
window closes, the units made since last time are reported.
"""

import asyncio
import time
from datetime import datetime

from asyncua import Client as OpcClient
from asyncua import ua

from opslab import factory, opcua
from opslab.advance import FOLDER, advance
from opslab.erp.client import Client
from opslab.mes import sync
from opslab.mes.client import Mes
from opslab.mes.report import report
from opslab.profile import load
from opslab.sim import handover
from opslab.sim.handover import Handover
from opslab.sim.run import HANDOVERS, read_log

COUNTERS = ("Main.Good", "Main.Rejected")


def order_on_line(events: list[dict], line_id: str) -> tuple[str, int] | None:
    """The ERPNext work order the line is on in the booked history, and how many units it still needs."""
    finished = {e["case"] for e in events if e["activity"] == "production finished"}
    started = [e for e in events if e["activity"] == "production started" and e["actor"] == line_id]
    if not started or started[-1]["case"] in finished:
        return None
    case = started[-1]["case"]
    name = next(e["documents"][0] for e in events if e["activity"] == "work order released" and e["case"] == case)
    reported = sum(e["data"]["qty"] for e in events if e["activity"] == "production reported" and e["case"] == case)
    return name, started[-1]["data"]["qty"] - reported


class Counts:
    """Adds up the line's counters, which start again at zero when the simulation is restarted."""

    def __init__(self):
        self.good = self.bad = 0  # not reported yet
        self.seen = [0, 0]

    def read(self, good: int, bad: int) -> None:
        for index, value in enumerate((good, bad)):
            new = value - self.seen[index] if value >= self.seen[index] else value
            self.seen[index] = value
            if index:
                self.bad += new
            else:
                self.good += new

    def take(self) -> tuple[int, int]:
        taken, self.good, self.bad = (self.good, self.bad), 0, 0
        return taken


async def _count(counts: Counts, alive, every: float, flush) -> None:
    due = time.monotonic() + every
    while alive():
        try:
            async with OpcClient(opcua.DEFAULT_URL) as client:
                nodes = {str(n.nodeid.Identifier): n for n in await opcua._variables(client.nodes.objects)}
                good, bad = (nodes[name] for name in COUNTERS)
                while alive():
                    values = [await node.read_data_value(raise_on_bad_status=False) for node in (good, bad)]
                    # Out of service while the simulation is stopped.
                    if all(v.StatusCode.is_good() for v in values):
                        counts.read(*(int(v.Value.Value) for v in values))
                        print(f"\r3D line: {counts.good} good, {counts.bad} bad since the last report ", end="")
                    if time.monotonic() >= due:
                        print()
                        flush()
                        due = time.monotonic() + every
                    await asyncio.sleep(1)
        except (OSError, TimeoutError, ua.UaError, ConnectionError, KeyError):
            await asyncio.sleep(1)


def run(line_id: str, minutes: float) -> None:
    enterprise = load()
    line = factory.line_in_3d(enterprise, line_id)
    erp, mes = Client(), Mes()
    print("bringing the company up to now")
    advance()
    current = order_on_line(read_log(FOLDER / "events.jsonl"), line_id)
    if not current:
        raise RuntimeError(f"{line_id} has no order to work on at the moment")
    sync.load_line(mes, enterprise, line)
    sync.send_orders(erp, mes, enterprise, line)
    since = datetime.now().replace(microsecond=0)
    counts = Counts()

    def flush() -> None:
        nonlocal since
        order = order_on_line(read_log(FOLDER / "events.jsonl"), line_id)
        good, bad = counts.take()
        now = datetime.now().replace(microsecond=0)
        if now <= since:
            return
        handover.record(FOLDER / HANDOVERS, Handover(line_id, since, now, good, bad))
        since = now
        try:
            advance()
            if order and good + bad:
                report(mes, order[0], good, bad)
        except Exception as error:  # the window stays in use; the counts are stored and `advance` books them later
            print(f"not all of it was recorded: {error}")
            return
        if order and good + bad:
            left = max(0, order[1] - good - bad)
            print(f"{now:%H:%M} {order[0]}: {good} good and {bad} bad recorded, {left} still to make")

    name, left = current
    print(f"{line_id} is handed over. It is on {name}, {left} units to go.")
    app = factory.launch(line_id)
    print("Accept opening the project, switch on OPC UA publishing if it is off, and press Play.")
    print(f"Units are recorded every {minutes:g} minutes and when you close the window.")
    try:
        asyncio.run(_count(counts, lambda: app.poll() is None, minutes * 60, flush))
    except KeyboardInterrupt:
        app.terminate()
    finally:
        print()
        flush()
        print(f"{line_id} is handed back to the simulator.")
