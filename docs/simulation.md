# Simulation

`uv run opslab simulate` runs the company from 1 January 2026. The simulation decides what happens and when;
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

## Time

Working days follow the Polish calendar. Shifts start at 06:00, 14:00 and 22:00 and last 7.5 hours; a line
pauses between them and over weekends. The same seed gives the same run.

## Event log

`data/runs/<run>/events.jsonl` has one JSON object per event: simulated `time`, `activity`, `case` (the order,
purchase, work order or month it belongs to), `actor`, `data` and the ERP `documents` created. Use it for process
analysis. ERPNext's own creation timestamps show when a record was written by the computer, not when the event
happened, and Sales and Purchase Orders carry only a date.

## Not modelled yet

- Disruptions: late or short deliveries, breakdowns, scrap, rejected goods, changes to OEM schedules.
- Changeovers between products.
- Labour and overhead in product cost: stock is valued at materials only.
- VAT settlement, corporate income tax, depreciation postings (depreciation is paid with other overheads).
- A starting order book, receivables or payables: the first weeks of a run are a warm-up.
- The supplier's invoice arrives with the goods.
