"""Start the systems the company runs on, and empty them when it is to start over."""

import secrets
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import psycopg

from opslab import clock, factory, historian, scada
from opslab.advance import FOLDER
from opslab.erp.client import Client, ErpError
from opslab.mail import Mailbox
from opslab.mes.client import Mes, MesError
from opslab.profile import load

INFRA = Path(__file__).resolve().parents[2] / "infra"
NOT_READY = (ErpError, MesError, RuntimeError, ValueError, KeyError, httpx.HTTPError, psycopg.Error)


def _run(stack: str, *command: str) -> None:
    subprocess.run(command, cwd=INFRA / stack, check=True)


def _passwords(stack: str) -> None:
    """OpenMES and the historian write their own in setup.sh. ERPNext's and the mail server's are written here, once."""
    env = INFRA / stack / ".env"
    if env.exists():
        return
    lines = (INFRA / stack / ".env.example").read_text().splitlines()
    env.touch(mode=0o600)
    env.write_text("".join(f"{x}Lab-{secrets.token_hex(8)}\n" if x.endswith("PASSWORD=") else f"{x}\n" for x in lines))


def _empty(stack: str) -> None:
    """Delete a system's data. Without passwords it has never been started, so there is nothing to delete."""
    env = INFRA / stack / ".env"
    if not env.exists():
        return
    _run(stack, "docker", "compose", "down", "--volumes")
    # The connector's key lives in the database that just went.
    env.write_text("".join(x for x in env.read_text().splitlines(keepends=True) if not x.startswith("API_KEY=")))


def wait(name: str, attempt, timeout: float = 600, pause: float = 3) -> None:
    """Containers are up before what runs in them answers."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            attempt()
            return
        except NOT_READY as error:
            if time.monotonic() > deadline:
                raise RuntimeError(f"{name} did not answer within {timeout / 60:g} minutes: {error}") from error
            time.sleep(pause)


def systems(reset: bool, log=print) -> None:
    """ERPNext, mail, OpenMES, the historian and SCADA, running and answering; with `reset`, empty."""
    if not shutil.which("docker"):
        raise RuntimeError("Docker is needed: see README.md")
    _passwords("erpnext")
    _passwords("mail")
    clock.real()  # an experiment may have left ERPNext in the past
    log("starting ERPNext (the first time takes some minutes)")
    _run("erpnext", "docker", "compose", "up", "--detach")
    wait("ERPNext", Client)
    if reset:
        log("emptying ERPNext, mail, OpenMES, the historian and SCADA")
        _run("erpnext", "sh", "reset.sh")
        _run("mail", "docker", "compose", "down", "--volumes")
        _empty("openmes")
        _empty("historian")
        _run("scada", "docker", "compose", "down", "--volumes")
        shutil.rmtree(FOLDER, ignore_errors=True)  # the history that was booked there
        wait("ERPNext", Client)
    log("starting mail, OpenMES, the historian and SCADA")
    _run("mail", "docker", "compose", "up", "--detach", "--build")
    wait("the mail server", lambda: Mailbox(load().company.purchasing_email), timeout=120)
    _run("openmes", "sh", "setup.sh")
    _run("historian", "sh", "setup.sh")
    _run("scada", "docker", "compose", "up", "--detach", "--build")
    wait("OpenMES", Mes)
    wait("the historian", lambda: historian.connect().close())
    wait("SCADA", lambda: scada.load(factory.line_in_3d(load(), "L2")), timeout=120)
