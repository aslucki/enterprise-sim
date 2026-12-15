# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 89% | 81% | 94% |
| B2B orders on time | 100% | 99% | 100% |
| Own-product orders on time | 81% | 56% | 94% |
| Days late, when late | 8.9 | 2.1 | 23.5 |
| Revenue, EUR M | 29.22 | 28.01 | 30.95 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 49% |
| Late penalties, EUR k | 141 | 33 | 322 |
| Operating profit, EUR M | 0.83 | 0.31 | 1.67 |
| Profit after 19% CIT, EUR M | 0.67 | 0.25 | 1.36 |
| Result against budget, EUR M | -1.14 | -1.66 | -0.30 |
| Cash at the end, EUR M | 4.02 | 3.57 | 4.57 |
| Lowest cash, EUR M | 1.56 | 1.43 | 1.64 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.76 | 1.62 | 1.86 |
| Late supplier deliveries | 50 | 44 | 63 |
| Breakdown hours | 735 | 459 | 986 |
| Preventive maintenance hours | 922 | 882 | 973 |
| Short deliveries | 19 | 10 | 27 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 4 | 0 | 39 |
| Hours waiting for parts | 145 | 0 | 470 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 37.5 | 26.7 | 57.5 |
| Parts rejected on receipt, thousand | 41.6 | 1.8 | 72.6 |
| Nonconformity reports | 157 | 79 | 302 |
| Customer complaints | 123 | 108 | 138 |
| Complaint costs, EUR k | 114 | 99 | 131 |
| Corrective actions closed | 44 | 36 | 51 |
| of which removed a cause | 7 | 1 | 10 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|
| `average-planning` | +7 (11) | +0.4 (8) | -0.2 (10) | +123 (0) | -37 (6) |
| `express` | -200 (0) | -0.8 (7) | -0.8 (6) | +48 (3) | -240 (4) |
| `quote-higher` | -308 (0) | +1.4 (10) | +5.0 (13) | -31 (18) | -175 (6) |
| `hold-prices` | +1 (8) | +2.0 (14) | +1.7 (10) | -32 (18) | +110 (15) |
| `no-overtime` | +26 (13) | -6.4 (4) | -17.9 (0) | +46 (7) | +59 (12) |
| `extra-operators` | -51 (6) | -0.8 (10) | +1.8 (10) | -4 (10) | -75 (8) |
| `no-corrective-actions` | -296 (1) | -1.7 (5) | -6.5 (4) | -20 (14) | -195 (4) |
| `motor-crisis-no-reaction` against `motor-crisis` | -886 (0) | -10.8 (1) | -6.6 (2) | +90 (0) | +392 (17) |
| `motor-crisis-buffered` against `motor-crisis` | +305 (18) | +4.2 (13) | +1.4 (10) | +1,567 (0) | +620 (19) |
| `careless-buyer` | +5 (2) | +0.0 (1) | +0.0 (1) | -1 (1) | -6 (1) |
| `motor-crisis-unread` against `motor-crisis` | -892 (0) | -9.9 (0) | -7.0 (0) | +93 (0) | +361 (19) |

- `average-planning`: Baseline, buying parts by the annual average instead of the forecast.
- `express`: Baseline, also paying for express transport when a part would otherwise run out.
- `quote-higher`: Baseline, quoting 5% above the list price: more margin on each order, fewer orders.
- `hold-prices`: Baseline, refusing every yearly price reduction: customers move part of their volume elsewhere.
- `no-overtime`: Baseline, with nobody asked to work overtime.
- `extra-operators`: Baseline, employing more operators than usual to cover absences and leavers.
- `no-corrective-actions`: Baseline, with nobody looking for causes: defects are sorted out and written off, and the reasons stay.
- `motor-crisis-no-reaction`: The motor crisis without turning to the second supplier.
- `motor-crisis-buffered`: The same crisis for a company that keeps six weeks of safety stock for parts instead of two.
- `careless-buyer`: Baseline, with a buyer who leaves a third of the messages for later and forgets one in five.
- `motor-crisis-unread`: The motor crisis with nobody entering what suppliers write.

## Other circumstances

Averages of the main measures when the world is different.

| Measure | `baseline` | `calm` | `motor-crisis` | `labour-shortage` | `tight-cash` | `l2-no-jams` |
|---|--:|--:|--:|--:|--:|--:|
| OEM orders on time | 89% | 94% | 85% | 85% | 88% | 90% |
| Own-product orders on time | 81% | 93% | 78% | 65% | 78% | 92% |
| Revenue, EUR M | 29.22 | 30.54 | 28.99 | 28.87 | 29.24 | 29.27 |
| Operating profit, EUR M | 0.83 | 2.40 | 0.38 | 0.79 | 0.83 | 0.89 |
| Lowest cash, EUR M | 1.56 | 1.65 | 1.56 | 1.56 | -1.23 | 1.56 |
| Hours waiting for parts | 145 | 8 | 477 | 94 | 149 | 176 |
| Units scrapped, thousand | 37.5 | 0.0 | 38.4 | 36.3 | 37.9 | 37.3 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
