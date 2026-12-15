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


def set_to(moment: datetime) -> None:
    """Make ERPNext believe it is `moment` now. Sessions opened before are not to be used afterwards."""
    already = FILE.exists()
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(f"{int(moment.timestamp() - time.time()):+d}")
    if not already:
        files = ("-f", "compose.yaml", "-f", "clock.yaml")
        _compose(*files, "up", "--detach", "--build", "backend")
        _compose("stop", "scheduler")
        _compose("restart", "frontend")  # it keeps the address of the backend it first saw
    _wait()


def real() -> None:
    """Back to the real time."""
    if not FILE.exists():
        return
    FILE.unlink()
    _compose("up", "--detach", "backend", "scheduler")
    _compose("restart", "frontend")
    _wait()
