# Bringing in a solution from outside

A process of the running company can be handed to software that is not part of the simulator. It is integrated the way
it would be in a real company: it gets an account in ERPNext and the department's mailbox, and it runs as its own
program, in any language. It does not import the simulator and does not see the event log.

```bash
uv run opslab snapshot restore before-crisis     # or any saved day
uv run opslab cutover purchasing                 # from now on the company's people no longer buy
uv run opslab live --to "2026-10-30 17:00" --run "python3 examples/reorder-point/purchasing.py"
uv run opslab snapshot restore before-crisis     # and back
```

## What can be handed over

| Process | What the company's people stop doing | What they do instead |
|---|---|---|
| `purchasing` | Ordering parts, reading what suppliers write, entering new dates, chasing late orders, covering shortages | |
| `planning.release` | Deciding what to make and how much | The planner releases draft work orders |
| `planning.sequence` | Deciding which work order a line takes next | |
| `sales.orders` | Reading customers' orders, entering and confirming them, handling what customers say is wrong | The sales clerk approves draft sales orders; enquiries stay with the clerk |

Goods are still received and inspected by the warehouse, and supplier invoices booked and paid by finance, from what
the orders in ERPNext say. Handing over another process needs the company to see what is done from outside: today it
reads purchase orders, work orders, sales orders and stock back from ERPNext.

The planning processes can be handed over one at a time or both:

```bash
uv run opslab cutover planning.release
uv run opslab live --to "2026-09-30 17:00" --run "python3 examples/make-to-stock/planning.py"
```

## What the solution gets

`cutover` writes `data/integration/solution.env`, for one ERPNext account holding the roles of everything handed over:

| Variables | For |
|---|---|
| `ERP_URL`, `ERP_API_KEY`, `ERP_API_SECRET`, `ERP_COMPANY` | ERPNext's REST API, as a user with standard roles |
| `MAIL_ADDRESS` | With `purchasing`: its mailbox |
| `SALES_MAIL_ADDRESS` | With `sales.orders`: the sales mailbox |
| `MAIL_PASSWORD`, `IMAP_HOST`, `IMAP_PORT`, `SMTP_HOST`, `SMTP_PORT` | With either: reading and writing mail |

ERPNext holds the suppliers with their addresses, which parts each sells, lead times, prices, bills of materials, stock,
work orders, purchase orders, sales orders and the sales forecast. Planning rules such as safety stock are the
solution's own.

## What purchasing has to do to be obeyed

- A supplier learns of an order only from mail. Submit the Purchase Order, then mail the supplier with its number
  (`PUR-ORD-2026-00042`) anywhere in the subject or text. A change or cancellation is told the same way.
- Suppliers read at noon and in the afternoon of working days, take the order as it then stands in ERPNext and answer
  with a confirmation. They understand nothing else in the message.
- An order needs what the company's own orders have: a warehouse, a delivery date and the supplier's tax template.
  A wrong one is booked as written.
- A supplier delivers only what it sells.

## What planning has to do to be obeyed

- The shop floor works from submitted Work Orders that take from Stores, go through Work In Progress and end in
  Finished Goods, and that nothing has been made of yet. Others are not seen.
- A Work Order left as a draft waits for the planner, who goes through the drafts in the morning and at one o'clock,
  releases them as they are and passes some over until the next time.
- A line does not start an order before its planned start date. With `planning.sequence` handed over it takes the
  ready order with the earliest one; otherwise the company picks by what customers wait for.
- A line starts an order only when all its parts are in stock. A submitted order can be re-dated or stopped until then.

## What order entry has to do to be obeyed

```bash
uv run opslab cutover sales.orders
uv run opslab live --to "2026-09-30 17:00" --run "python3 examples/order-entry/orders.py"
```

- Orders arrive as mail to sales, the order itself as a PDF laid out the customer's way. Enquiries come to the same
  mailbox and are the clerk's: leave them unread.
- The company knows an order from a submitted Sales Order with the customer's number in `po_no`, a delivery date, the
  Finished Goods warehouse and the customer's tax template. It takes new ones into its order book in the morning and
  early in the afternoon. What the order says is what is planned, shipped and invoiced, right or wrong.
- A draft waits for the clerk, who approves drafts at the same hours, passes some over until the next time and catches
  most that differ from what the customer sent (`draft_error_caught`), correcting them.
- A customer learns that its order is in only from mail that names its number. It then looks at the Sales Orders under
  that number: one that differs from what it ordered may be disputed, and without a confirmation it writes again.
- ERPNext takes no delivery date before the day of entry. An order entered late says that day.
- A delivery that falls short, or a wrong product, is answered by a mail; the rest has to be ordered anew in ERPNext.

## Time

The company lives from one stop to the next, four hours of an office day apart by default (`--step`). At each stop
`--run` is called and waited for, with the simulated moment in `OPSLAB_NOW`, the way a scheduler would call a job. A
service that runs on its own needs no `--run`: give `--pause` seconds, and read the moment from `data/integration/now`.
Dates the program puts on documents and mail should be that moment, not the computer's.

A working day took about 40 seconds when measured (early September 2026), mostly ERPNext booking and printing the company's documents. The
history is replayed once, when `live` starts.

## Judging it

`live` ends with what happened to production and delivery in the period. Run the same days without `cutover` to have
the company's own buyer to compare with:

```bash
uv run opslab snapshot restore before-crisis
uv run opslab live --to "2026-10-30 17:00"
```

Read units produced before the hours lines waited for parts: a line that stops and never starts again reports no hours.
Profit is left out, since a premium paid on an order placed from outside is in ERPNext's books and not in the log.

## Limits

- All mailboxes share one password, so the solution could read more than purchasing's. It is not meant to.
- The planner does not judge a draft: a wrong one is released as written.
- The example for order entry does not handle a delivery that fell short, and reads only the orders' own PDF layouts.
- Express transport cannot be ordered from outside: suppliers read order numbers, not requests.
- Between stops the company does nothing, so a solution reacts at the earliest at the next stop.
