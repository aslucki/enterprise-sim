# Mail

Purchasing and suppliers write to each other. The mail server, in [infra/mail](../infra/mail/), is Dovecot for the
mailboxes and Postfix for sending; every message stays on this machine, whatever its address. Purchasing's address is
`purchasing_email` in [company.yaml](../enterprise/company.yaml), each supplier's is in
[supply.yaml](../enterprise/supply.yaml).

## From suppliers

| Message | When it arrives |
|---|---|
| Order confirmation: what was ordered and the planned delivery date | The day of the order, or the next working day |
| New delivery date | Shortly before the goods were due, at once when the supplier has stopped, or a few hours after being asked to hurry |
| Part delivery: what came, what is still to come and when | With the truck |
| Cancellation confirmed | After the supplier has read that an order was cancelled |

A message quotes the company's order number from ERPNext and is dated with simulated time.

Each supplier writes in its own way: wording, date and number formats, and document layout, set in
[texts.yaml](../src/opslab/texts.yaml). The texts were written by Claude, which matters when a Claude model is the one
being tested on them. Some are easy to misread on purpose: an old date beside the new one, a week number, an unrelated
closure mentioned in passing, or a confirmation whose date is only in the attachment.

| Attached PDF | Comes with |
|---|---|
| Order confirmation: parts, quantities, prices, delivery date | The confirmation message |
| Invoice: what was accepted, prices, VAT, due date | A message to accounts, when the goods have been received |
| Delivery note: what came on the truck | The same message |

Invoices and delivery notes go to `accounts_email`. Nobody reads that mailbox: the simulation books the invoice itself.
The company's own orders reach the supplier's mailbox with the order as ERPNext prints it.

## To suppliers

A supplier cannot see ERPNext. It learns of an order only from mail: when it reads a message that quotes a purchase
order number (`PUR-ORD-2026-00042`), it takes that order as it stands in ERPNext at that moment, as if it were
attached. Suppliers read at noon and in the afternoon of working days.

| What the order shows | What the supplier does |
|---|---|
| A submitted order it did not have | Accepts it, confirms, and delivers after its lead time |
| Other quantities than before | Changes what it will send and confirms |
| Cancelled or closed | Stops the delivery and confirms |
| Nothing changed | Answers with the date it expects |

The wording of the message does not matter. A draft order, or another supplier's, is ignored. The simulated buyer
sends the orders it places and, three working days after a date has passed, a reminder.

If an order is cancelled or reduced and the supplier is not told, the truck still comes, and the warehouse takes no
more than the order asks for. The rest is sent back and logged as a refused delivery.

## Using the mailboxes

Any mail program will do: IMAP on `localhost` port 1143 and SMTP on port 1025, both without encryption. The user name
is the address and the password, the same for all, is in `infra/mail/.env`; sending needs none.

## Who reads purchasing's mail

The simulated buyer, morning and afternoon. A message read is marked as read on the server, and a new date in it is
entered on the order in ERPNext, unless the buyer forgets (see the buyer's figures in [simulation.md](simulation.md)).
The buyer does not parse the text: they act on the facts the message was written from. A person or program taking over
the mailbox has only the text.

## Sales' mail

Customers write to `sales_email`, each in its own words and with a PDF purchase order, and a customer whose order is
not in the books after three days writes again. A simulated clerk reads the mailbox morning and afternoon, marks the
mail read and enters the order in ERPNext, unless it is left for a few days (a tenth of the orders) or forgotten (3%).
Until it is entered the company knows nothing of the order: planning and shipping read the open orders and the day each
is to leave from ERPNext. A date changed by hand there changes when the goods leave; quantity changes and cancellations
are not read yet. When an order is entered the customer is sent a confirmation with the order as ERPNext prints it,
kept in the customer's mailbox as read; the customer's own order number is in it. History simulated before this was
added has none.

B2B customers ask for quotations by mail too, in their own words. The clerk enters the enquiry as an opportunity in
ERPNext; the quotation can only be written once it is there, so an enquiry left lying delays the answer, and the customer
writes again after three days. The quotation goes to the customer as ERPNext prints it, and a won quotation comes back
as an order. A lost one is not told to the company: ERPNext marks it lost at once.

When goods leave, the customer gets a dispatch advice with the delivery note, and the invoice follows by mail a little
later, both as ERPNext prints them and quoting the customer's own order number. Payments are not mailed.

Complaints reach `quality_email`, in the customer's words and quoting its own order number. A quality desk reads that
mailbox morning and afternoon; a tenth of the mail waits a few days and 3% is forgotten, so that the customer writes
again after three days. The complaint is opened in ERPNext as an issue, the customer is sent an acknowledgement, and only
then is it looked into: the 8D corrective action that car makers ask for and the time to the answer start from the day
it is opened. Closing it sends the customer the cause.

## Limits

Suppliers do not understand what a message says beyond the order number: no questions, negotiation or requested dates.
They send no invoices by mail. A new run booked in ERPNext empties all mailboxes first.
