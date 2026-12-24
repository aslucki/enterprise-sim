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
from opslab.sim.run import RUNS, History, read_log
from opslab.sim.scenario import load_scenario

FOLDER = RUNS / "erp"


class Company:
    """The booked company, replayed once and then taken further as often as asked."""

    def __init__(self, log=print):
        if not (FOLDER / "events.jsonl").exists():
            raise RuntimeError("nothing to continue: run `opslab simulate` first")
        self.log = log
        self.history = None

    def advance(self, to: datetime | None = None) -> tuple[Counter, date, list]:
        """What was booked, by activity, up to which day, and every event of the history so far.

        Up to now, unless `to` names a simulated moment: then up to it, with ERPNext's clock set there.
        """
        settings = json.loads((FOLDER / "run.json").read_text())
        if to and "reached" in settings and to < datetime.fromisoformat(settings["reached"]):
            raise RuntimeError(f"ERPNext already holds history up to {settings['reached']}")
        # Before anything is booked, so that nothing booked lies in ERPNext's future.
        if to:
            clock.set_to(to)
        else:
            clock.real()
        if self.history is None:
            self._open(settings)
            already = len(read_log(FOLDER / "events.jsonl"))
        else:
            self.books.erp.login()
            self.book.post = Post(self.enterprise)  # the mail server drops a connection left idle
            already = len(self.history.events)
        if to:
            until, stop = to.date(), to
        else:
            until = min(date.today(), rates.last_covered(rates.load()))
            stop = datetime.now() if until == date.today() else None
        try:
            run = self.history.run(until, stop)
        finally:
            self.book.mirror.finish(to)
        return Counter(event.activity for event in run.events[already:]), until, run.events

    def _open(self, settings: dict) -> None:
        self.enterprise, client = load(), Client()
        try:
            # From the last stored publication on, so that the request is never for an empty period.
            rates.fetch(max(rates.load(rates.PATH)), date.today(), rates.LOCAL)
        except httpx.HTTPError as error:
            self.log(f"note: could not fetch new exchange rates ({error})")
        Loader(client, self.enterprise, log=lambda _: None).exchange_rates()
        self.books = Books(client, self.enterprise)
        if not self.books.has_postings():
            raise RuntimeError("ERPNext is empty: run `opslab simulate` first")
        self.book = Booker(self.books, Post(self.enterprise), Mirror(self.enterprise))
        scenario = load_scenario(settings["scenario"])
        self.history = History(
            self.enterprise, settings["seed"], scenario, book=self.book, log=lambda _: None, resume=True
        )

    def close(self) -> None:
        if self.history:
            self.history.close()


def advance(log=print, to: datetime | None = None) -> tuple[Counter, date, list]:
    """`Company.advance` once."""
    company = Company(log)
    try:
        return company.advance(to)
    finally:
        company.close()
