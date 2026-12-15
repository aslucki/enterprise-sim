# Starting from a chosen day

An experiment runs the company from the same day more than once, each time with someone else doing a job. It needs
the company built up to that day, a way back to it, and ERPNext believing that it is that day.

```bash
uv run opslab simulate --scenario motor-crisis --until 2026-08-31   # on an emptied ERPNext, see the README
uv run opslab snapshot save before-crisis
# ... work in ERPNext and the mailboxes, as of that day ...
uv run opslab advance --to "2026-09-02 08:00"                       # the company lives until then
uv run opslab snapshot restore before-crisis                        # and back
```

## The simulated clock

`advance --to` and `snapshot restore` set ERPNext's clock, and OpenMES's when it runs, to the simulated moment, from
which they run on: documents
made without a date get that day's, and lists judge "overdue" by it. Only the process answering requests is given the
clock ([ERPNext](../infra/erpnext/clock.yaml) and [OpenMES](../infra/openmes/clock.yaml), using libfaketime; OpenMES's
database keeps the real time, the application sets its timestamps); ERPNext's scheduler is stopped meanwhile.
`opslab advance` without `--to`, and `opslab up`, return to the real time.

Between two calls of `advance` the company stands still. Whatever is done in ERPNext or sent by mail in between
happens at the moment the clock shows: suppliers read it at their next round, noon or afternoon of a working day.

The mail server keeps the real time. Messages from suppliers are dated with simulated time, but the server stamps a
message you send with today's date, and your mail program writes that date into it unless told otherwise.

## What a snapshot holds

ERPNext's database, all mailboxes and the run's history, in `data/snapshots/`, and OpenMES's database if OpenMES is
running when saving. Not the historian or SCADA. A snapshot saved without OpenMES leaves OpenMES as it is.
Saving takes seconds, restoring under a minute. A snapshot fits the code and company definition it was made with:
after changing either, the replay refuses and the snapshot has to be made again.

## One order from call-off to payment

```bash
uv run opslab snapshot restore before-crisis        # or any saved day
uv run opslab advance --to "2026-09-25 08:00"       # three weeks, a few minutes
uv run opslab trace                                 # the latest OEM order; or name one: trace SO-00575
```

`trace` follows a sales order through the run's event log: the quotation if there was one, the work orders whose output
was shipped for it, the production on the line, the parts those were made of and the purchase orders and deliveries
behind them, nonconformities and complaints, shipment, invoice and payment. It then looks every document up in ERPNext
and the line's work orders up in OpenMES (L2 only, see [mes](mes.md)), and checks that things happened in a possible
order: parts before use, goods made before shipping, invoice after shipment, payment after invoice. What disagrees is
listed; otherwise it says `all agree`. It changes nothing, so going back is the snapshot restore above.
