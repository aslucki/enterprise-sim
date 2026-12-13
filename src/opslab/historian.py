"""Keep every change of the line's PLC variables in TimescaleDB (infra/historian)."""

import os
from datetime import datetime
from pathlib import Path

import psycopg

ENV_FILE = Path(__file__).resolve().parents[2] / "infra" / "historian" / ".env"
CLOCK = "Main.Clock"  # changes with every PLC scan, so it is stored beside the other values, not as one of them
INSERT = "INSERT INTO signals (time, sim_ms, line, tag, value) VALUES (%s, %s, %s, %s, %s)"


def connect() -> psycopg.Connection:
    env = {}
    if ENV_FILE.exists():
        env = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line)
    password = os.environ.get("HISTORIAN_PASSWORD") or env.get("DB_PASSWORD")
    if not password:
        raise RuntimeError(f"no {ENV_FILE}: run infra/historian/setup.sh")
    return psycopg.connect(host="127.0.0.1", port=int(env.get("HISTORIAN_PORT", "5433")), dbname="historian",
                           user="historian", password=password, connect_timeout=3, autocommit=True)  # fmt: skip


class Recorder:
    """Writes changes as they come. Without a historian the line runs all the same, unrecorded."""

    def __init__(self, line_id: str, database=None):
        self.line = line_id
        self.sim_ms: int | None = None
        self.database = database
        if database is None:
            try:
                self.database = connect()
            except (RuntimeError, psycopg.Error) as error:
                print(f"note: not recording, no historian ({str(error).strip()})")

    def rows(self, changes: list[tuple[datetime, str, object]]) -> list[tuple]:
        result = []
        for time, tag, value in sorted(changes, key=lambda c: (c[0], c[1] != CLOCK)):
            if tag.count(".") > 1:  # the insides of timers and station blocks: the program's own variables say it
                continue
            if tag == CLOCK:
                self.sim_ms = int(value)
            elif isinstance(value, bool | int | float):
                result.append((time, self.sim_ms, self.line, tag, float(value)))
        return result

    def __call__(self, changes: list[tuple[datetime, str, object]]) -> None:
        rows = self.rows(changes)
        if not rows or self.database is None:
            return
        try:
            with self.database.cursor() as cursor:
                cursor.executemany(INSERT, rows)
        except psycopg.Error as error:
            print(f"note: recording stopped ({str(error).strip()})")
            self.database = None
