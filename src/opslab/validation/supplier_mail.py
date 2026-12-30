"""What it is worth to the company when its buyer has help with reading supplier mail.

The help shows the buyer each change as it arrives; the buyer stays and decides. Three steps, in
`uv run python -m opslab.validation.supplier_mail`:

    export FOLDER   write one simulated year of supplier mail to FOLDER/mails.jsonl, for a model to read
    score FOLDER    compare FOLDER/answers.jsonl with what each mail was written from
    effect SHARE    run the company with mail that never waits and of which this share is read wrongly

A line of answers.jsonl has the mail's `id`, the `order` number, the `type` (confirmation, new date, same date,
part delivery, cancellation) and the `date` now meant.
"""

import base64
import json
import random
import re
import sys
import zlib
from datetime import date
from pathlib import Path
from statistics import mean

import yaml

from opslab.mail import Correspondence
from opslab.sim.scenario import load_scenario
from opslab.validation.common import Criterion, change, enterprise, measures, run_all, simulate

SEEDS = range(501, 561)
MAIL_SEED = 501  # the year whose mail is read
SCENARIOS = ("baseline", "motor-crisis")
SHOWN = (
    "waiting_hours",
    "on_time_oem",
    "on_time_b2b",
    "on_time_own",
    "penalties",
    "urgency_cost",
    "profit_after_holding",
)
# Criteria, with the sign that makes an improvement positive.
CRITERIA = {"waiting_hours": -1, "on_time_oem": 1, "penalties": -1}


def _pdf_text(content: bytes) -> str:
    """What the simulator's own PDFs put on the page."""
    texts = []
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", content, re.S):
        data = zlib.decompress(base64.a85decode(stream.strip(), adobe=True))
        texts += [re.sub(rb"\\(.)", rb"\1", t) for t in re.findall(rb"\(((?:\\.|[^()\\])*)\) Tj", data)]
    return " | ".join(t.decode("latin-1") for t in texts)


def year_of_mail() -> list[tuple[dict, dict]]:
    """Every supplier mail of one year as the company gets it, each with what it was written from."""
    events = simulate(load_scenario("motor-crisis"), MAIL_SEED).events
    writer, numbers, out = Correspondence(enterprise()), {}, []
    for e in events:
        if e.activity != "supplier wrote":
            continue
        number = numbers.setdefault(e.case, f"PUR-ORD-2026-{len(numbers) + 1:05d}")
        data = dict(e.data)
        kind, expected = data["kind"], str(data.get("expected") or "")[:10] or None
        if kind == "new date" and str(data.get("was"))[:10] == expected:
            kind = "same date"
        message = writer.supplier(data, number, e.time)
        mail = {"from": str(message["From"]), "sent": e.time.date().isoformat(), "subject": str(message["Subject"])}
        mail["body"] = message.get_body(("plain", "html")).get_content().strip()
        for attached in message.iter_attachments():
            mail["attachment_text"] = _pdf_text(attached.get_content())
        out.append((mail, {"order": number, "type": kind, "date": expected, "supplier": data["supplier"]}))
    random.Random(MAIL_SEED).shuffle(out)
    return out


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def export(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    mails = [{"id": i, **mail} for i, (mail, _) in enumerate(year_of_mail(), 1)]
    (folder / "mails.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in mails))
    print(f"{len(mails)} mails in {folder / 'mails.jsonl'}")


def score(folder: Path) -> None:
    key = lambda m: (m["subject"], m["sent"], m["body"])  # noqa: E731
    truth = {key(mail): told for mail, told in year_of_mail()}
    styles = yaml.safe_load((Path(__file__).parents[1] / "texts.yaml").read_text())
    week = lambda day: date.fromisoformat(day).isocalendar()[:2]  # noqa: E731
    answers = {a["id"]: a for a in _lines(folder / "answers.jsonl")}
    wrong, read = [], _lines(folder / "mails.jsonl")
    for mail in read:
        told, said = truth[key(mail)], answers.get(mail["id"], {})
        same = said.get("date") == told["date"]
        if not same and styles[told["supplier"]]["dates"] == "week" and said.get("date") and told["date"]:
            same = week(said["date"]) == week(told["date"])
        if (said.get("order"), said.get("type")) != (told["order"], told["type"]) or not same:
            wrong.append(mail["id"])
    print(f"{len(read)} mails, {len(wrong)} read wrongly: {wrong}")


def arms(wrong: float) -> dict[str, dict]:
    return {
        "today": {},
        "with help": {"mail_late": 0, "mail_overlooked": wrong},
        "half the gain": {"mail_late": 0.05, "mail_overlooked": 0.015},
    }


def _one(seed: int, scenario: str, policy: dict) -> dict:
    run = simulate(change(load_scenario(scenario), {"policy": policy}), seed)
    return {key: measures(run.events)[key] for key in SHOWN}


def effect(wrong: float) -> None:
    chosen = arms(wrong)
    wanted = [(s, sc, a) for sc in SCENARIOS for a in chosen for s in SEEDS]
    found = run_all(_one, [(s, sc, chosen[a]) for s, sc, a in wanted])
    results = dict(zip(wanted, found, strict=True))
    for scenario in SCENARIOS:
        print(f"\n## {scenario}")
        for arm in list(chosen)[1:]:
            for key in SHOWN:
                values = [results[s, scenario, arm][key] - results[s, scenario, "today"][key] for s in SEEDS]
                signed = Criterion(key, [CRITERIA.get(key, 1) * v for v in values])
                middle, low, high = Criterion(key, values).interval()
                verdict = signed.verdict if key in CRITERIA else ""
                today = mean(results[s, scenario, "today"][key] for s in SEEDS)
                spread = f"{middle:>+12,.3f} ({low:+,.3f} to {high:+,.3f})"
                print(f"{arm:14}{key:22}today {today:>14,.3f}  change {spread} {verdict}")


if __name__ == "__main__":
    step, value = sys.argv[1:3]
    if step == "effect":
        effect(float(value))
    else:
        {"export": export, "score": score}[step](Path(value))
