# Mail

Suppliers write to purchasing. The mail server is Dovecot, run from [infra/mail](../infra/mail/), and purchasing's
mailbox is `purchasing_email` in [company.yaml](../enterprise/company.yaml).

| Message | When it arrives |
|---|---|
| Order confirmation: what was ordered and the planned delivery date | The day of the order, or the next working day |
| New delivery date | Shortly before the goods were due, at once when the supplier has stopped, or a few hours after being asked to hurry |
| Part delivery: what came, what is still to come and when | With the truck |

A message quotes the company's order number from ERPNext and is dated with simulated time. The texts come from fixed
templates, in English.

## Reading it

Any IMAP client will do: server `localhost`, port 1143, no encryption, user `purchasing@herschel-drive.example`,
password in `infra/mail/.env`. The server listens on this machine only.

## Who reads it

The simulated buyer, morning and afternoon. A message read is marked as read on the server, and a new date in it is
entered on the order in ERPNext, unless the buyer forgets (see the buyer's figures in [simulation.md](simulation.md)).
The buyer does not parse the text: they act on the facts the message was written from. A person or program taking over
the mailbox has only the text.

## What it does not do yet

Nothing is sent from the company, and suppliers do not answer. An order typed in, cancelled or changed by hand in
ERPNext does not reach the supplier. A new run booked in ERPNext empties the mailbox first.
