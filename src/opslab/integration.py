"""Hand a process to a solution from outside, and let the company live on beside it (docs/integration.md).

The solution gets what a real integration would get: its own account in ERPNext and the department's mailbox. It is a
separate program that knows nothing of the simulator.
"""

import json
import os
import shlex
import subprocess
import time
from datetime import datetime, timedelta
from datetime import time as clock_time
from pathlib import Path

from opslab import mail
from opslab.advance import FOLDER, Company
from opslab.erp.client import Client
from opslab.erp.load import Loader
from opslab.profile import load
from opslab.sim.calendar import is_working_day
from opslab.sim.company import PROCESSES
from opslab.sim.measures import ROWS, SCALE, measure

DATA = Path(__file__).resolve().parents[2] / "data" / "integration"
# What the account of each process may do, by ERPNext's standard roles.
ROLES = {
    "purchasing": ("Purchase User", "Purchase Manager", "Purchase Master Manager", "Stock User", "Manufacturing User")
}
# Measures a change of purchasing can move, and that the event log holds for orders placed from outside too.
RESULTS = ("on_time_oem", "on_time_b2b", "on_time_own", "days_late", "penalties", "stock", "waiting_hours",
           "late_deliveries", "short_deliveries")  # fmt: skip
DAY_STARTS, DAY_ENDS = clock_time(8), clock_time(17)


def _settings() -> dict:
    path = FOLDER / "run.json"
    if not path.exists():
        raise RuntimeError("no booked company: run `opslab simulate`, or restore a snapshot")
    settings = json.loads(path.read_text())
    if "reached" not in settings:
        raise RuntimeError("the booked history was not finished")
    return settings


def cutover(process: str) -> Path:
    """From the moment the history has reached, the company's people no longer do `process`. Returns the file with
    what a solution needs to take it over."""
    if process not in PROCESSES:
        raise ValueError(f"no process {process!r} that can be handed over; there are: {', '.join(PROCESSES)}")
    settings = _settings()
    if process in settings.get("cutover", {}):
        raise RuntimeError(f"{process} was handed over on {settings['cutover'][process]}")
    enterprise, erp = load(), Client()
    Loader(erp, enterprise, log=lambda _: None).purchasing_master_data()
    address = enterprise.company.purchasing_email
    account = address.replace("@", ".integration@")
    if not erp.get("User", account):
        erp.insert("User", {"email": account, "first_name": f"{process.title()} integration", "send_welcome_email": 0})
    erp.update("User", account, {"roles": [{"role": role} for role in ROLES[process]]})
    secret = erp.call("frappe.core.doctype.user.user.generate_keys", user=account)["api_secret"]
    host, imap_port, password = mail._settings()
    values = {
        "ERP_URL": str(erp.http.base_url),
        "ERP_API_KEY": erp.get("User", account)["api_key"],
        "ERP_API_SECRET": secret,
        "ERP_COMPANY": enterprise.company.name,
        "MAIL_ADDRESS": address,
        "MAIL_PASSWORD": password,
        "IMAP_HOST": host,
        "IMAP_PORT": str(imap_port),
        "SMTP_HOST": host,
        "SMTP_PORT": str(mail.smtp_port()),
    }
    DATA.mkdir(parents=True, exist_ok=True)
    target = DATA / f"{process}.env"
    target.touch(mode=0o600)
    target.write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    settings.setdefault("cutover", {})[process] = settings["reached"]
    (FOLDER / "run.json").write_text(json.dumps(settings))
    return target


def next_moment(moment: datetime, hours: float) -> datetime:
    """`hours` later, or the next working morning when that falls outside the office's day."""
    later = moment + timedelta(hours=hours)
    if later.date() == moment.date() and DAY_STARTS <= later.time() <= DAY_ENDS and is_working_day(later.date()):
        return later
    day = moment.date()
    if moment.time() >= DAY_STARTS or not is_working_day(day):
        day += timedelta(days=1)
    while not is_working_day(day):
        day += timedelta(days=1)
    return datetime.combine(day, DAY_STARTS)


def _environment() -> dict[str, str]:
    values = {}
    for process in _settings().get("cutover", {}):
        lines = (DATA / f"{process}.env").read_text().splitlines()
        values |= dict(line.split("=", 1) for line in lines)
    return values


def live(to: datetime, step: float = 4, run: str = "", pause: float = 0, log=print) -> str:
    """Let the company live until `to`, a few hours at a time, and report how it did.

    `run` is called at every stop, as a scheduled job would be; the company waits for it. A solution that runs on its
    own needs no `run`: give `pause` seconds at each stop for it to act.
    """
    start = moment = datetime.fromisoformat(_settings()["reached"])
    if to <= start:
        raise ValueError(f"the history already reaches {start}")
    company = Company(log)
    events = company.advance(start)[2]  # sets ERPNext's clock
    environment = os.environ | _environment()
    DATA.mkdir(parents=True, exist_ok=True)
    while moment < to:
        (DATA / "now").write_text(moment.isoformat())
        if run:
            job = subprocess.run(shlex.split(run), env=environment | {"OPSLAB_NOW": moment.isoformat()})
            if job.returncode:
                raise RuntimeError(f"the job failed at {moment} with exit code {job.returncode}")
        time.sleep(pause)
        following = min(next_moment(moment, step), to)
        if following.date() != moment.date():
            log(f"{following:%a %d %b}")
        moment = following
        events = company.advance(moment)[2]
    company.close()
    return report(events, start, moment)


def report(events: list, since: datetime, until: datetime) -> str:
    result = measure(load(), events, until.date(), since.date())
    lines = [f"{since:%d %b} to {until:%d %b %Y}"]
    made = sum(e.data["qty"] for e in events if e.activity == "production finished" and e.time >= since)
    # A line that stops for good never reports how long it waited, so what it made is shown first.
    lines.append(f"  {'Units produced':36}{made:>10,}")
    for key, label, style in ROWS:
        if key in RESULTS:
            value = result[key] * SCALE.get(key, 1)
            lines.append(f"  {label:36}{'-' if value != value else style.format(value):>10}")
    return "\n".join(lines)
