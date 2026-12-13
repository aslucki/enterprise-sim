"""Show the variables of an OPC UA server in the terminal. A browser cannot speak opc.tcp."""

import asyncio

from asyncua import Client, Node, ua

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


def follow(url: str, alive, every: float = 1.0) -> None:
    """Show the variables whenever a server is there, for as long as `alive()` says to go on."""

    async def run():
        while alive():
            try:
                await _watch(url, every, once=False, alive=alive)
            except (OSError, TimeoutError, ua.UaError, ConnectionError):
                await asyncio.sleep(every)

    asyncio.run(run())


def watch(url: str, every: float = 1.0, once: bool = False) -> None:
    try:
        asyncio.run(_watch(url, every, once))
    except KeyboardInterrupt:
        pass
    except OSError as error:
        raise RuntimeError(f"no OPC UA server at {url} (is publishing switched on in the simulator?)") from error
