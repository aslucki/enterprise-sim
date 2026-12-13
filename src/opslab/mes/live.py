"""Show the line station by station in OpenMES while it runs: each station's state and how many units it has done."""

import base64
import json
import re
import subprocess
from pathlib import Path

from opslab.mes.client import Mes, MesError
from opslab.profile import Line

COMPOSE = Path(__file__).resolve().parents[3] / "infra" / "openmes" / "compose.yaml"
# The PLC's station states (factory/<line>/plc/program.st) in OpenMES's words.
STATES = {0: "IDLE", 1: "RUNNING", 2: "WAITING", 3: "FAULT", 4: "STOPPED"}

# OpenMES registers signals only through its web forms, so this does in the container what the forms do.
REGISTER = """
$set = json_decode(base64_decode('%s'), true);
$line = App\\Models\\Line::where('code', $set['line'])->firstOrFail();
$connection = App\\Models\\MachineConnection::updateOrCreate(['name' => $set['line'].' PLC'],
    ['protocol' => 'opcua', 'line_id' => $line->id, 'is_active' => true]);
foreach ($set['tags'] as $tag) {
    $station = App\\Models\\Workstation::where('code', $tag['station'])->firstOrFail();
    App\\Models\\MachineTag::updateOrCreate(['machine_connection_id' => $connection->id, 'address' => $tag['address']],
        ['workstation_id' => $station->id, 'name' => $tag['name'], 'signal_type' => $tag['signal'],
         'data_type' => $tag['type'], 'is_active' => true]);
}
echo 'connection:'.$connection->id;
"""


def tags(line: Line) -> list[dict]:
    """A state and a unit count per station; the last one is the tester, so it counts good and bad apart."""
    result = []
    for number, station in enumerate(line.stations, 1):
        last = number == len(line.stations)
        for name, signal, address, kind in [
            ("state", "state", f"Main.State{number}", "string"),
            ("good", "good_count", "Main.Good" if last else f"Main.S{number}.Cycles", "int"),
            *([("rejected", "reject_count", "Main.Failed", "int")] if last else []),
        ]:
            tag = {"station": station.id, "name": f"{station.id} {name}", "signal": signal}
            result.append(tag | {"address": address, "type": kind})
    return result


def register(line: Line) -> int:
    """The id of the line's machine connection, created or brought up to date."""
    payload = base64.b64encode(json.dumps({"line": line.id, "tags": tags(line)}).encode()).decode()
    command = ["docker", "compose", "-f", str(COMPOSE), "exec", "-T", "backend", "php", "artisan", "tinker"]
    done = subprocess.run([*command, "--execute", REGISTER % payload], capture_output=True, text=True, timeout=120)
    found = re.search(r"connection:(\d+)", done.stdout)
    if not found:
        raise MesError(f"could not register the line's signals:\n{(done.stdout + done.stderr)[-800:]}")
    return int(found[1])


def reading(address: str, value) -> dict:
    """One value of one PLC variable as OpenMES takes it."""
    states = address.startswith("Main.State")
    return {"node_id": address, "value": STATES[int(value)] if states else int(value)}


def send(mes: Mes, connection: int, values: dict) -> None:
    readings = [reading(address, value) for address, value in values.items()]
    mes.post(f"machine-connections/{connection}/signals", {"readings": readings})
