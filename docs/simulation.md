# Simulation

`uv run opslab simulate` runs the company from 1 January 2026 up to now, so that what ERPNext shows as overdue
really is. The simulation decides what happens and when;
ERPNext records each event as it occurs, and the same events are written to a log for analysis.

## World and company

The simulation is in two halves. The [world](../src/opslab/sim/world/) is what the company cannot change by deciding:
customers, suppliers, its own people, goods and machines. The [company](../src/opslab/sim/company/) is what it decides
and records. They meet only in [interface.py](../src/opslab/sim/interface.py), and a scenario's `policy` section is the
company's while the others describe the world. The rules are in
[ADR 1](adr/0001-world-and-company.md).

## What happens

| When | Event | Rule |
|---|---|---|
| Once a week | Each customer orders each of its contracted products | Average demand ±15%; the OEM on Monday morning |
| Any working day | A B2B customer asks for a quotation | Answered within days; won or lost a few weeks later |
| Once a year, February to April | Contracted customers ask for a lower price | Part of it is granted; what is refused costs volume |
| Every working day, early | Production planning | Keep OEM and own products in stock (6 and 15 days of demand); build B2B to order; one work order is at most a day of line time |
| Between work orders | Preventive maintenance | Each station is serviced after its interval of running hours |
| During shifts | Lines work | OEM orders first, then B2B by due date, then stock; a work order starts only when all its parts are in stock |
| A few hours after a truck arrives | Incoming inspection | Defective parts that are noticed are refused, returned and not paid for |
| With each finished work order | Final inspection | Bad units are scrapped; a high share of scrap opens a nonconformity report |
| Days after a shipment | Customer complaint | If a bad unit slipped through; contained, traced and closed within weeks, at a cost |
| After a report or a car maker's complaint | Corrective action | A quality engineer looks for the cause on the line or at the supplier |
| Morning and afternoon | The sales clerk reads customer mail | Orders are entered in ERPNext; some wait a few days, a few are forgotten until the customer writes again |
| Morning and afternoon | The quality desk reads customer complaints | A complaint is opened in ERPNext and only then looked into; some wait, a few are forgotten until the customer writes again |
| Morning and afternoon | The buyer reads supplier mail | New dates are entered on the orders; a few are left or forgotten |
| Every working day | Reminders | An order three working days past its date is asked about |
| Mondays | Purchasing | Order up to what the forecast needs for the supplier's lead time, one week and 10 safety days, in lots of 500 |
| Every working day | Shortage check | A part that would run out before its delivery is bought from a second supplier, if it has one |
| Monthly | Forecast | What the company expects to sell in each of the next 12 weeks |
| Once a year | Budget | Sales, materials, pay, overheads and depreciation planned by month |
| Mondays | Cash forecast | Thirteen weeks ahead, from what is owed, on order and expected |
| Month end | Close | Depreciation and overdraft interest are booked and the month is set beside the budget |
| Mondays | Staffing | Who has left, who is off, and how much of each department's work the rest can do |
| On the due date | Shipping and invoicing | An order leaves when its whole quantity is in stock, as the warehouse's records show it; if the shelves hold less, the pick fails and nothing leaves |
| By payment terms | Payments | In EUR, at the NBP rate of the day |
| Month end | Payroll and overheads | Booked in PLN with employee and employer contributions and income tax |
| 10th, 15th, 20th | Salaries and overheads, ZUS (social and health insurance), payroll income tax | EUR is changed into PLN to pay them |
| The 20th | Corporate income tax | 19% of the year's profit so far, less earlier advances; taxable profit is taken to equal accounting profit |
| The 25th | VAT | Last month's output less input VAT is declared and paid; an excess of input VAT carries over |

## Who knows what

Purchasing decides on what the company's records hold, not on what is so: the stock of parts, what open work orders
still need, and what each purchase order still has to bring and when. In a booked run these are read from ERPNext, so a
change made there by hand changes what the company does. Move a delivery date out, and the shortage check may turn to
a second supplier. The goods themselves arrive when the supplier sends them; the warehouse takes no more than the order
still asks for and sends the rest back.

Suppliers [write](mail.md): they confirm orders, announce new dates and say when a delivery is incomplete. A new date
is on the order only once the buyer has read the message and entered it. The buyer reads morning and afternoon, up to
`mail_per_day` messages, leaves some for later (`mail_late`) and forgets some (`mail_overlooked`); these are invented
and set in the scenario. Each reading is kept in `data/runs/erp/readings.jsonl`, and a
replay uses it instead of reading again. A supplier hears of an order, a change or a cancellation only by
[mail](mail.md). Forecasting still works from the simulation's own books. Runs without
ERPNext have no records to differ from.

## Customer orders

An order arrives by mail and waits for the sales clerk, who enters it and confirms it. The clerk leaves some for later
(`order_late`), forgets some (`order_overlooked`) and types some wrong (`order_mistyped`): a quantity, a date, a price
or a product, or the order twice. An accepted quotation is not typed again. What the warehouse ships, planning covers
and finance invoices is what the order book says, not what the customer asked for. In a booked run the order book is
read from ERPNext.

| Mistake | What follows |
|---|---|
| Seen on the confirmation (`order_error_noticed`) | The customer writes; the clerk corrects or cancels what has not left yet |
| Too few units | The customer takes them and writes for the rest, which is late from the date it asked for |
| Too many, or the order twice | What was not ordered comes back the next working day |
| Wrong product | All of it comes back, and the customer writes |
| Wrong price | The customer pays no more than its own price |

All these figures are invented.

## Quotations and prices

Part of each B2B customer's needs (30%) is not contracted. The customer asks for a quotation, and takes it or not
depending on four things: the price against what competitors charge, a lead time later than wanted because the line
is loaded, the company's recent delivery record with that customer, and how long the answer took. At the market
price, on the wanted date, about one quotation in three is won, which adds up to the demand the company is sized for.
A lost quotation names the reason and the competitor who got it.

Competitors' prices move around the list prices from month to month. They also move what distributors buy of the own
products. In spring the OEM and B2B customers ask for a price reduction. The company grants a share of it, and part
of the volume it refuses to reduce goes elsewhere.

All the figures behind this are invented. The rules to experiment with are the quoted price, the time to quote and
the share of a reduction that is granted:

```bash
uv run opslab compare baseline quote-higher hold-prices
```

## What ERPNext holds

Budgets by cost centre and account, depreciation, equipment purchases and interest as journal entries (there is no
asset register). Employees, with the date each joined and left (absences are only in the event log: leave records would need
Frappe's separate HR application). Opportunities and quotations, lost ones with their reason and competitor, and contract prices after a review.
Orders, deliveries, receipts, invoices, payments and journal entries; work orders with job cards; a Quality
Inspection for every part received and every finished work order; Non Conformance reports; customer complaints as
Issues; breakdowns and preventive maintenance of stations as Downtime Entries. ERPNext stamps some fields of
quality records with the computer's clock (creation, resolution times): use the event log for durations.

## Scenarios

A file in [scenarios/](../scenarios/) says what goes wrong and which rules the company follows.

| Scenario | What it is |
|---|---|
| `calm` | Nothing goes wrong; the reference |
| `baseline` (default) | A normal year: see below |
| `motor-crisis` | Baseline, plus the only motor supplier delivers nothing in September and October |
| `motor-crisis-buffered` | The same crisis with six weeks of safety stock for parts instead of two |
| `no-corrective-actions` | Baseline, with nobody looking for the causes of defects |
| `quote-higher` | Baseline, quoting 5% above the list price |
| `hold-prices` | Baseline, refusing every yearly price reduction |
| `average-planning` | Baseline, buying parts by the annual average instead of the forecast |
| `express` | Baseline, also paying for express transport |
| `careless-buyer` | Baseline, with a buyer who leaves a third of the messages for later and forgets one in five |
| `motor-crisis-unread` | The motor crisis with nobody entering what suppliers write |
| `motor-crisis-no-reaction` | The motor crisis without turning to the second supplier |
| `labour-shortage` | Baseline, with more people leaving and successors harder to find |
| `no-overtime` | Baseline, with nobody asked to work overtime |
| `extra-operators` | Baseline, employing 6% more operators |
| `tight-cash` | Baseline, starting with little cash and a small overdraft |
| `l2-no-jams` | Baseline, with the gear motor line free of uneven times and jams: what they cost over a year |

Disruptions available: causes of defects that last (above), short deliveries, demand drifting from the forecast, late supplier deliveries (as often as each supplier's
`on_time` figure says), supplier
outages, line breakdowns with a few long repairs, scrap, defective supplier lots, customer complaints, seasonal demand and urgent OEM
orders, customers paying late, and penalties on late OEM deliveries. Company rules that can be changed: how purchasing plans and reacts to shortages, safety
stock of finished goods and parts, the purchasing review period, how long maintenance may be postponed and how much inspection catches.

## Forecast and supply

The OEM sends a schedule of 12 weeks. The week it orders is firm; further out it is less accurate, and it does not
announce urgent orders. For other customers the company forecasts from its sales plan and the season, slowly corrected
by what has been ordered. Demand for each product also drifts away from the plan. Purchasing covers what this forecast
needs; `average-planning` buys by the annual average instead.

Deliveries are late, or come short with the rest following days later, and a supplier can stop altogether. A supplier
says so shortly before the goods were due, or at once when it has stopped. A few parts have a second supplier, dearer
and with its own lead time, used when a line would otherwise stand. Express transport can bring a delivery some days
sooner for a share of its value. It is off by default: with the figures used here it costs more than it saves in a
normal year, though it helps the OEM in a crisis. To see what each is worth:

```bash
uv run opslab compare baseline express average-planning
uv run opslab compare motor-crisis motor-crisis-no-reaction
```

## People

Staff are simulated as capacity. People are off sick (more in winter) or on leave (more in summer), some leave the
company, and a successor takes weeks to find and a month to learn the job. The plant employs more operators than its
lines have positions, to cover normal absence. What the people at work cannot do is partly made up by overtime, up to
a limit and at half as much again per hour. What is still missing has an effect:

| Short of | Effect |
|---|---|
| Line operators | Lines run slower |
| Quality staff | Inspections catch less, corrective actions take longer |
| Maintenance technicians | Repairs and services take longer |
| Sales | Quotations are answered later |
| Procurement | Purchase orders go out later |
| Warehouse | Some shipments wait |

Management, finance, product development, HR and IT only cost money. Absence and turnover rates are invented.

```bash
uv run opslab compare baseline labour-shortage no-overtime extra-operators
```

## Finance

The budget is made at the start of the year from the sales plan: it knows the season, but none of what can go wrong.
Each month's actual results are set beside it. The cash forecast adds what customers and suppliers owe, the goods on
order, expected sales, pay and equipment purchases; it leaves out taxes on sales and profit.

Cash can run down into an overdraft, which costs interest and has a limit. A supplier payment that would pass the limit
waits, and a supplier left waiting ships later. The equipment in the year's plan is put off while the forecast goes
below zero. Fixed assets are depreciated in equal monthly amounts. Opening figures and the plan are in
[finance.yaml](../enterprise/finance.yaml).

```bash
uv run opslab finance
uv run opslab compare baseline tight-cash
```

`finance` also lists what a unit of each product costs: materials, the line's operators, and everything else spread by
line time. It is a figure for judging prices; ERPNext values stock at materials only.

## Quality and traceability

Stock is used first in, first out, in lots: parts keep the purchase they came with, finished goods the work order
that made them. A defective supplier lot that passes incoming inspection shows up as extra scrap on the line, and a
few of its units reach the customer. The event log links every shipment to its work orders and every work order to
its part lots, so a complaint can be traced back to a delivery.

## Causes and corrective actions

Besides the odd bad lot and the usual scrap, a station can drift or a supplier's process can go wrong. Such a cause
keeps raising defects until a corrective action removes it, or until months later it goes away by itself. The event
log does not say when one starts: the company has to notice it in its nonconformities and complaints.

A nonconformity report, or a complaint from a car maker, starts a corrective action on the line or the supplier it
points to, if none is open there. Actions wait for a free engineer, complaints first, take one to a few weeks, and do
not always succeed; some find nothing, because there was only chance to find. While a supplier is under investigation
its deliveries are sorted more carefully.

The causes that arise in a run depend only on its seed, so scenarios with different rules meet the same ones:

```bash
uv run opslab compare no-corrective-actions baseline
```

The number of engineers, how long actions take and how often they succeed are company rules in the scenario.

Three rules add limits and unevenness. A work order does not take exactly its nominal time (`pace_spread`). Finished
goods have room for a number of days of each product's demand, and a line does not start more (`warehouse_days`). A
supplier that is owed money past its date holds its deliveries (`credit_hold`). The spread and the room are
assumptions, not figures from a source.

## Stations

Each line is a row of stations, listed in [production.yaml](../enterprise/production.yaml); the line stops when one
of them does. A station's chance of breaking down grows with the running hours since its last service, so postponing
maintenance (`service_interval_factor` above 1) saves planned stops and costs unplanned ones. Stations are not yet
simulated unit by unit: no cycle times of their own and no buffers between them. L2's are in the 3D line.

A new scenario is a few lines of YAML, optionally starting from another with `extends`.

## Speed losses from the 3D line

A line runs below its ideal rate for more reasons than breakdowns, maintenance and scrap, which are simulated here.
For lines without a 3D model that remainder is derived from the planned OEE. For L2 it comes from the
[3D run](factory.md): `uv run opslab measure L2 --save` stores the share of its steady output that the line still makes
with uneven process times and jams, and the baseline scenario uses it. Changeovers are then not counted for that line.

## Measures

The [baseline](baseline.md) records them for the company as it is run today.

`simulate` prints them by month; `compare` puts scenarios side by side, averaged over several seeds and leaving
out the start-up months:

```bash
uv run opslab compare calm baseline motor-crisis motor-crisis-buffered
```

On time (by customer segment), days late, revenue, prices against list, quotations sent and won, penalties, operating profit, cash, month-end stock, late
supplier deliveries, short and express deliveries, orders to second suppliers, rejected parts, nonconformities, complaints and their cost, breakdown and maintenance hours, hours lines waited for parts, and scrap. They are computed from the event
log at constant EUR: operating profit leaves out exchange differences, and ERPNext's books remain the accounting
record. The same seed gives every scenario the same customers, so differences come from what was changed.

## Handing a line over

A line can be run elsewhere for a while, such as in [3D](factory.md). For that time the simulation makes nothing on it
and takes the reported good and bad units for the order that was on the line; the rest of the company carries on. The
reported part is received into stock at once, and the rest when the order is complete. Handovers are kept with the run's log, because replaying
the history needs them.

## Keeping it running

```bash
uv run opslab advance
```

brings a booked company up to today: it fetches new exchange rates, replays the run from the beginning to rebuild
its state (well under a second), checks that the replay matches what was booked, and books only what is new. Run it
whenever the data should be current, for example once a day from cron. The history lives in `data/runs/erp/`;
after changing the code, the company definition or the scenario, the replay no longer matches and `advance`
refuses: reset ERPNext and simulate again.

## Time

Working days follow the Polish calendar. Shifts start at 06:00, 14:00 and 22:00 and last 7.5 hours; a line
pauses between them and over weekends. The same seed and scenario give the same run.

## Event log

`data/runs/erp/events.jsonl` (runs without ERP: `data/runs/<run>/`) has one JSON object per event: simulated `time`, `activity`, `case` (the order,
purchase, work order or month it belongs to), `actor`, `data` and the ERP `documents` created. Use it for process
analysis. ERPNext's own creation timestamps show when a record was written by the computer, not when the event
happened, and Sales and Purchase Orders carry only a date.

## Not modelled yet

- Goods returned by customers, changes to orders already placed.
- Ordinary transport cost (part of other overheads); express shipping to customers.
- New customers and prospects, tenders for new OEM parts, and the engineering time a quotation takes.
- Forecasts for suppliers, capacity planning from the forecast, building stock ahead of a season.
- Rework and acceptance by concession; extra inspection cost; blocking suspect stock after a complaint.
- The engineers' time and the price of a corrective action; preventive actions.
- Individual skills, shift rosters, temporary workers, pay rises, sick pay rules.
- Changeovers between products.
- Labour and overhead in stock value: stock is valued at materials only.
- An asset register, tax depreciation, disposals; loans other than the overdraft; dividends.
- Individual payslips: contributions and tax are computed from department averages.
- A starting order book, receivables or payables: the first weeks of a run are a warm-up.
- The supplier's invoice arrives with the goods.
