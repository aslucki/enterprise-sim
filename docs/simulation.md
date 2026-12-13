# Simulation

`uv run opslab simulate` runs the company from 1 January 2026 up to today, so that what ERPNext shows as overdue
really is. The simulation decides what happens and when;
ERPNext records each event as it occurs, and the same events are written to a log for analysis.

## What happens

| When | Event | Rule |
|---|---|---|
| Once a week | Each customer orders each of its products | Average demand ±15%; the OEM on Monday morning |
| Every working day, early | Production planning | Keep OEM and own products in stock (4 and 10 days of demand); build B2B to order; one work order is at most a day of line time |
| During shifts | Lines work | OEM orders first, then B2B by due date, then stock; a work order starts only when all its parts are in stock |
| Mondays | Purchasing | Order up to what covers the supplier's lead time, one week and 10 safety days, in lots of 500 |
| On the due date | Shipping and invoicing | An order leaves when its whole quantity is in stock |
| By payment terms | Payments | In EUR, at the NBP rate of the day |
| Month end, then the 10th | Payroll and overheads | Booked in PLN; EUR is changed to pay them |
| The 25th | VAT | Last month's output less input VAT is declared and paid; an excess of input VAT carries over |

## Scenarios

A file in [scenarios/](../scenarios/) says what goes wrong and which rules the company follows.

| Scenario | What it is |
|---|---|
| `calm` | Nothing goes wrong; the reference |
| `baseline` (default) | A normal year: see below |
| `motor-crisis` | Baseline, plus the only motor supplier delivers nothing in September and October |
| `motor-crisis-buffered` | The same crisis with six weeks of safety stock for parts instead of two |

Disruptions available: late supplier deliveries (as often as each supplier's `on_time` figure says), supplier
outages, line breakdowns with a few long repairs, scrap with occasional bad lots, seasonal demand and urgent OEM
orders, customers paying late, and penalties on late OEM deliveries. Company rules that can be changed: safety
stock of finished goods and parts, and the purchasing review period.

A new scenario is a few lines of YAML, optionally starting from another with `extends`.

## Measures

`simulate` prints them by month; `compare` puts scenarios side by side, averaged over several seeds and leaving
out the start-up months:

```bash
uv run opslab compare calm baseline motor-crisis motor-crisis-buffered
```

On time (by customer segment), days late, revenue, penalties, operating profit, cash, month-end stock, late
supplier deliveries, breakdown hours, hours lines waited for parts, and scrap. They are computed from the event
log at constant EUR: operating profit leaves out exchange differences, and ERPNext's books remain the accounting
record. The same seed gives every scenario the same customers, so differences come from what was changed.

## Time

Working days follow the Polish calendar. Shifts start at 06:00, 14:00 and 22:00 and last 7.5 hours; a line
pauses between them and over weekends. The same seed and scenario give the same run.

## Event log

`data/runs/<run>/events.jsonl` has one JSON object per event: simulated `time`, `activity`, `case` (the order,
purchase, work order or month it belongs to), `actor`, `data` and the ERP `documents` created. Use it for process
analysis. ERPNext's own creation timestamps show when a record was written by the computer, not when the event
happened, and Sales and Purchase Orders carry only a date.

## Not modelled yet

- Short deliveries, goods rejected at inspection, customer returns, changes to orders already placed.
- Overtime, expediting, second suppliers: the company cannot yet react beyond its planning rules.
- Changeovers between products.
- Labour and overhead in product cost: stock is valued at materials only.
- Corporate income tax, depreciation postings (depreciation is paid with other overheads).
- A starting order book, receivables or payables: the first weeks of a run are a warm-up.
- The supplier's invoice arrives with the goods.
