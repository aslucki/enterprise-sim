"""Keep the company as it stands, to start several experiments from the same day.

A snapshot holds what the company knows and what happened: ERPNext's database, the mailboxes and the run's history.
OpenMES, the historian and SCADA are not in it.
"""

import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from opslab import clock
from opslab.advance import FOLDER

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = ROOT / "data" / "snapshots"
ERP, MAIL = ROOT / "infra" / "erpnext", ROOT / "infra" / "mail"
MAIL_VOLUME = "opslab-mail_mail"
TOOLS = "debian:13-slim"  # for tar


def _run(folder: Path, *command: str) -> str:
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command[:4])} failed: {(result.stderr or result.stdout)[-800:]}")
    return result.stdout


def _root_password() -> str:
    lines = (ERP / ".env").read_text().splitlines()
    return next(line.split("=", 1)[1] for line in lines if line.startswith("DB_ROOT_PASSWORD="))


def _bench(*arguments: str) -> str:
    """ERPNext's own tool, on the real time: to the database client, its certificate is not yet valid in the past."""
    return _run(ERP, "docker", "compose", "exec", "-T", "-e", "LD_PRELOAD=", "backend", "bench", "--site", "erp",
                *arguments)  # fmt: skip


def _mail(folder: Path, script: str) -> None:
    """Run a shell command with the mailboxes at /mail and the snapshot at /snapshot, while nobody uses them."""
    _run(MAIL, "docker", "compose", "stop", "dovecot")
    try:
        _run(MAIL, "docker", "run", "--rm", "-v", f"{MAIL_VOLUME}:/mail", "-v", f"{folder}:/snapshot", TOOLS,
             "sh", "-c", script)  # fmt: skip
    finally:
        _run(MAIL, "docker", "compose", "start", "dovecot")


def reached() -> datetime:
    """The simulated moment up to which the booked history goes."""
    return datetime.fromisoformat(json.loads((FOLDER / "run.json").read_text())["reached"])


def save(name: str) -> Path:
    target = SNAPSHOTS / name
    if target.exists():
        raise RuntimeError(f"there is already a snapshot {name!r}: {target}")
    moment = reached()
    output = _bench("backup")
    database = next(line.split()[1] for line in output.splitlines() if line.startswith("Database:"))
    target.mkdir(parents=True)
    bench = "/home/frappe/frappe-bench"
    path = database if database.startswith("/") else f"{bench}/{database.removeprefix('./')}"
    _run(ERP, "docker", "compose", "cp", f"backend:{path}", str(target / "database.sql.gz"))
    _mail(target, f"tar czf /snapshot/mail.tgz -C /mail . && chown {os.getuid()}:{os.getgid()} /snapshot/mail.tgz")
    shutil.copytree(FOLDER, target / "run")
    (target / "moment").write_text(moment.isoformat())
    return target


def restore(name: str) -> datetime:
    """Put the company back as it was, and ERPNext's clock to that moment."""
    source = SNAPSHOTS / name
    if not (source / "moment").exists():
        known = ", ".join(sorted(p.name for p in SNAPSHOTS.glob("*"))) or "none"
        raise RuntimeError(f"no snapshot {name!r}; there are: {known}")
    moment = datetime.fromisoformat((source / "moment").read_text())
    inside = "/tmp/opslab-restore.sql.gz"
    _run(ERP, "docker", "compose", "cp", str(source / "database.sql.gz"), f"backend:{inside}")
    _bench("restore", inside, "--db-root-username", "root", "--db-root-password", _root_password())
    _mail(source, "find /mail -mindepth 1 -delete && tar xzf /snapshot/mail.tgz -C /mail")
    shutil.rmtree(FOLDER, ignore_errors=True)
    shutil.copytree(source / "run", FOLDER)
    clock.set_to(moment)
    return moment
