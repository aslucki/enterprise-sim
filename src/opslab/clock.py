"""What time ERPNext believes it is.

Normally the real time. For an experiment on a past period it is set to a simulated moment, from which it runs on,
so that whoever works in ERPNext then gets that day's dates.
"""

import subprocess
import time
from datetime import datetime
from pathlib import Path

import httpx

from opslab.erp.client import Client, ErpError

FOLDER = Path(__file__).resolve().parents[2] / "infra" / "erpnext"
FILE = FOLDER / "clock" / "now" / "faketime"  # seconds from the real time, as libfaketime reads it
MES = FOLDER.parent / "openmes"
MES_FILE = MES / "clock" / "now" / "faketime"


def current() -> datetime | None:
    """The simulated moment, or None when ERPNext keeps the real time."""
    if not FILE.exists():
        return None
    return datetime.fromtimestamp(time.time() + int(FILE.read_text()))


def _compose(*arguments: str) -> None:
    subprocess.run(["docker", "compose", *arguments], cwd=FOLDER, check=True, capture_output=True)


def _wait() -> None:
    deadline = time.monotonic() + 180
    while True:
        try:
            Client()
            return
        except (ErpError, OSError, ValueError, httpx.HTTPError) as error:
            if time.monotonic() > deadline:
                raise RuntimeError(f"ERPNext did not answer after the clock changed: {error}") from error
            time.sleep(2)


def _erp_clocked() -> bool:
    """Whether the running ERPNext reads the clock file: starting it the ordinary way again leaves the file behind."""
    result = subprocess.run(["docker", "compose", "ps", "backend", "--format", "{{.Image}}"], cwd=FOLDER,
                            capture_output=True, text=True)  # fmt: skip
    return "clock" in result.stdout


def mes_running() -> bool:
    """OpenMES is optional: it follows the clock only while its stack is up."""
    if not (MES / ".env").exists():
        return False
    result = subprocess.run(["docker", "compose", "ps", "--status", "running", "-q", "backend"], cwd=MES,
                            capture_output=True, text=True)  # fmt: skip
    return bool(result.stdout.strip())


def _mes_wait() -> None:
    from opslab.mes.client import Mes, MesError  # imported late: it reads the .env files

    deadline = time.monotonic() + 180
    while True:
        try:
            Mes()
            return
        except (MesError, OSError, KeyError, ValueError, httpx.HTTPError) as error:
            if time.monotonic() > deadline:
                raise RuntimeError(f"OpenMES did not answer after the clock changed: {error}") from error
            time.sleep(2)


_mes_on_clock = False  # known for this process once OpenMES has been seen running with the clock


def _mes_clocked() -> bool:
    result = subprocess.run(["docker", "compose", "ps", "backend", "--format", "{{.Image}}"], cwd=MES,
                            capture_output=True, text=True)  # fmt: skip
    return MES_FILE.exists() and "openmes-clock" in result.stdout


def _mes_set(offset: str) -> None:
    global _mes_on_clock
    MES_FILE.parent.mkdir(parents=True, exist_ok=True)
    if _mes_on_clock or _mes_clocked():
        MES_FILE.write_text(offset)
        _mes_on_clock = True
        return
    MES_FILE.write_text(offset)
    subprocess.run(["docker", "compose", "-f", "compose.yaml", "-f", "clock.yaml", "up", "--detach", "--build",
                    "backend", "reverb"], cwd=MES, check=True, capture_output=True)  # fmt: skip
    subprocess.run(["docker", "compose", "restart", "proxy"], cwd=MES, check=True, capture_output=True)
    _mes_on_clock = True
    _mes_wait()


def set_to(moment: datetime) -> None:
    """Make ERPNext, and OpenMES when it runs, believe it is `moment` now. Earlier sessions are not to be used."""
    offset = f"{int(moment.timestamp() - time.time()):+d}"
    if mes_running():
        _mes_set(offset)
    already = FILE.exists() and _erp_clocked()
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(offset)
    if not already:
        files = ("-f", "compose.yaml", "-f", "clock.yaml")
        _compose(*files, "up", "--detach", "--build", "backend")
        _compose("stop", "scheduler")
        _compose("restart", "frontend")  # it keeps the address of the backend it first saw
    _wait()


def mes_to(moment: datetime) -> bool:
    """Set OpenMES's clock to `moment`, whatever ERPNext's is: for one event after another in a run. False when
    OpenMES is not running."""
    if not MES_FILE.exists() and not mes_running():
        return False
    _mes_set(f"{int(moment.timestamp() - time.time()):+d}")
    return True


def mes_real() -> None:
    _mes_real()


def _mes_real() -> None:
    global _mes_on_clock
    _mes_on_clock = False
    if not MES_FILE.exists():
        return
    MES_FILE.unlink()
    if mes_running():
        subprocess.run(["docker", "compose", "up", "--detach", "backend", "reverb"], cwd=MES, check=True,
                       capture_output=True)  # fmt: skip
        subprocess.run(["docker", "compose", "restart", "proxy"], cwd=MES, check=True, capture_output=True)
        _mes_wait()


def real() -> None:
    """Back to the real time."""
    _mes_real()
    if not FILE.exists():
        return
    FILE.unlink()
    _compose("up", "--detach", "backend", "scheduler")
    _compose("restart", "frontend")
    _wait()
