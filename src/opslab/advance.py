"""Bring the booked company up to now: replay its history and book what has happened since."""

import json
from collections import Counter
from datetime import date, datetime

import httpx

from opslab import clock, rates
from opslab.erp.actions import Books
from opslab.erp.book import Booker
from opslab.erp.client import Client
from opslab.erp.load import Loader
from opslab.mail import Post
from opslab.mes.mirror import Mirror
from opslab.profile import load
from opslab.sim.run import RUNS, read_log, simulate
from opslab.sim.scenario import load_scenario

FOLDER = RUNS / "erp"


def advance(log=print, to: datetime | None = None) -> tuple[Counter, date, list]:
    """What was booked, by activity, up to which day, and every event of the history so far.

    Up to now, unless `to` names a simulated moment: then up to it, with ERPNext's clock set there.
    """
    if not (FOLDER / "events.jsonl").exists():
        raise RuntimeError("nothing to continue: run `opslab simulate` first")
    settings = json.loads((FOLDER / "run.json").read_text())
    if to and "reached" in settings and to < datetime.fromisoformat(settings["reached"]):
        raise RuntimeError(f"ERPNext already holds history up to {settings['reached']}")
    # Before anything is booked, so that nothing booked lies in ERPNext's future.
    if to:
        clock.set_to(to)
    else:
        clock.real()
    enterprise, client = load(), Client()
    try:
        # From the last stored publication on, so that the request is never for an empty period.
        rates.fetch(max(rates.load(rates.PATH)), date.today(), rates.LOCAL)
    except httpx.HTTPError as error:
        log(f"note: could not fetch new exchange rates ({error})")
    Loader(client, enterprise, log=lambda _: None).exchange_rates()
    books = Books(client, enterprise)
    if not books.has_postings():
        raise RuntimeError("ERPNext is empty: run `opslab simulate` first")
    already = len(read_log(FOLDER / "events.jsonl"))
    if to:
        until, stop = to.date(), to
    else:
        until = min(date.today(), rates.last_covered(rates.load()))
        stop = datetime.now() if until == date.today() else None
    scenario = load_scenario(settings["scenario"])
    mirror = Mirror(enterprise)
    book = Booker(books, Post(enterprise), mirror)
    try:
        run = simulate(
            enterprise, until, settings["seed"], scenario, book=book, log=lambda _: None, resume=True, stop=stop
        )
    finally:
        mirror.finish(to)
    return Counter(event.activity for event in run.events[already:]), until, run.events
