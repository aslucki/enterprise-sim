"""EUR rates of the National Bank of Poland (table A), kept in the repository so runs are reproducible."""

import csv
from bisect import bisect_left
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "reference" / "nbp_eur.csv"
# Written by `opslab advance`, so that keeping the simulator running does not change tracked files.
LOCAL = ROOT / "data" / "nbp_eur.csv"
API = "https://api.nbp.pl/api/exchangerates/rates/a/eur/{start}/{end}/?format=json"


def fetch(start: date, end: date, path: Path = PATH) -> int:
    rows = []
    while start <= end:
        # The API serves at most a year or so per request.
        chunk_end = min(end, start + timedelta(days=360))
        response = httpx.get(API.format(start=start, end=chunk_end), timeout=30)
        response.raise_for_status()
        rows += [(r["effectiveDate"], r["mid"]) for r in response.json()["rates"]]
        start = chunk_end + timedelta(days=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["published", "pln_per_eur"])
        writer.writerows(rows)
    return len(rows)


def load(*paths: Path) -> dict[date, float]:
    published = {}
    for path in paths or (PATH, LOCAL):
        if path.exists():
            with path.open() as file:
                published |= {date.fromisoformat(r["published"]): float(r["pln_per_eur"]) for r in csv.DictReader(file)}
    return published


def last_covered(published: dict[date, float]) -> date:
    """The last day whose rate is already settled: the first weekday after the latest publication."""
    day = max(published) + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def rate_for(day: date, published: dict[date, float]) -> float:
    """The rate for a tax point on `day`: the last one published before it, never the same day's."""
    days = sorted(published)
    i = bisect_left(days, day)
    if i == 0 or day > last_covered(published):
        raise ValueError(f"no rate on file for {day}")
    return published[days[i - 1]]
