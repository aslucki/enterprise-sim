"""Show the variables of an OPC UA server in the terminal. A browser cannot speak opc.tcp."""

import asyncio
import logging
from datetime import UTC, datetime

from asyncua import Client, Node, ua

# When the window closes the library reports the lost connection with tracebacks; we handle that ourselves.
logging.getLogger("asyncua").setLevel(logging.CRITICAL)

DEFAULT_URL = "opc.tcp://127.0.0.1:4843"  # where the desktop app publishes a PLC program's variables


async def _variables(node: Node) -> list[Node]:
    found = []
    for child in await node.get_children():
        if child.nodeid.NamespaceIndex == 0:  # the server's own diagnostics
            continue
        if await child.read_node_class() == ua.NodeClass.Variable:
            found.append(child)
        else:
            found += await _variables(child)
    return found


async def _read(node: Node) -> str:
    result = await node.read_data_value(raise_on_bad_status=False)
    # The simulator marks values as out of service while it is not running.
    return str(result.Value.Value) if result.StatusCode.is_good() else "-"


async def _watch(url: str, every: float, once: bool, alive=lambda: True) -> None:
    async with Client(url) as client:
        nodes = await _variables(client.nodes.objects)
        names = [str(n.nodeid.Identifier) for n in nodes]  # the variable's full name
        width = max(map(len, names), default=0)
        while alive():
            values = [await _read(n) for n in nodes]
            lines = [f"{name:{width}}  {value}" for name, value in sorted(zip(names, values, strict=True))]
            clear = "" if once else "\033[2J\033[H"
            print(clear + f"{url}: {len(nodes)} variables\n" + "\n".join(lines), flush=True)
            if once:
                return
            await asyncio.sleep(every)


class _Changes:
    """What the server reports between two ticks, and the latest good value of every variable."""

    def __init__(self, names: dict):
        self.names = names
        self.latest: dict = {}
        self.pending: list = []

    def datachange_notification(self, node: Node, value, data) -> None:
        name = self.names[node.nodeid]
        reported = data.monitored_item.Value
        if not reported.StatusCode.is_good():  # out of service while the simulation is stopped
            self.latest.pop(name, None)
            return
        stamp = reported.SourceTimestamp
        stamp = stamp.replace(tzinfo=UTC) if stamp else datetime.now(UTC)
        self.latest[name] = value
        self.pending.append((stamp, name, value))


async def listen(url: str, alive, on_tick, every: float = 0.5, prefix: str = "Main.") -> None:
    """Subscribe to a program's variables whenever a server is there, for as long as `alive()` says to go on.

    Each tick calls `on_tick(latest values, changes since the last tick as (time, name, value))`.
    """
    while alive():
        try:
            async with Client(url) as client:
                nodes = await _variables(client.nodes.objects)
                names = {n.nodeid: str(n.nodeid.Identifier) for n in nodes}
                wanted = [n for n in nodes if names[n.nodeid].startswith(prefix)]
                changes = _Changes(names)
                subscription = await client.create_subscription(100, changes)
                await subscription.subscribe_data_change(wanted, queuesize=100)
                while alive():
                    await asyncio.sleep(every)
                    await client.check_connection()
                    taken, changes.pending = changes.pending, []
                    on_tick(changes.latest, taken)
        except (OSError, TimeoutError, ua.UaError, ConnectionError):
            await asyncio.sleep(every)


def table(values: dict) -> str:
    width = max(map(len, values), default=0)
    return "\n".join(f"{name:{width}}  {value}" for name, value in sorted(values.items()))


def watch(url: str, every: float = 1.0, once: bool = False) -> None:
    try:
        asyncio.run(_watch(url, every, once))
    except KeyboardInterrupt:
        pass
    except OSError as error:
        raise RuntimeError(f"no OPC UA server at {url} (is publishing switched on in the simulator?)") from error
