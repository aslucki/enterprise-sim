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
