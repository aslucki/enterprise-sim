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

## What it does not do yet

Nobody in the company reads the mail: what a message says is entered in ERPNext by the simulation itself, at about the
time it arrives. Nothing is sent from the company, and suppliers do not answer. A new run booked in ERPNext empties the
mailbox first.
