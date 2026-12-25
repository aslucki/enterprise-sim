"""One supplier message announcing a later date, from the running mailbox. Writes video/src/mail.json. Changes nothing.

uv run python video/scripts/mail.py
"""

import email
import email.policy
import json
from pathlib import Path

from opslab.mail import Mailbox
from opslab.profile import load

OUT = Path(__file__).resolve().parents[1] / "src" / "mail.json"


def main():
    box = Mailbox(load().company.purchasing_email)
    numbers = box._check(box.imap.search(None, "FROM", '"lingang-micromotor.example"'))[0].split()
    found = []
    for number in numbers:
        raw = box._check(box.imap.fetch(number, "(BODY.PEEK[])"))[0][1]
        message = email.message_from_bytes(raw, policy=email.policy.default)
        body = message.get_body(("plain",)).get_content().strip()
        found.append({"from": message["From"], "subject": message["Subject"], "date": message["Date"], "body": body})
    late = [m for m in found if any(w in (m["subject"] + m["body"]).lower() for w in ("delay", "new date", "later"))]
    chosen = (late or found)[-1]
    OUT.write_text(json.dumps(chosen, indent=1))
    print(len(found), json.dumps(chosen, indent=1))


if __name__ == "__main__":
    main()
