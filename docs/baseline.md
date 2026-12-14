# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 96% | 90% | 100% |
| B2B orders on time | 100% | 98% | 100% |
| Own-product orders on time | 89% | 62% | 99% |
| Days late, when late | 11.3 | 1.8 | 36.9 |
| Revenue, EUR M | 29.24 | 28.01 | 31.21 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 78 | 0 | 237 |
| Operating profit, EUR M | 0.90 | 0.47 | 1.80 |
| Profit after 19% CIT, EUR M | 0.73 | 0.38 | 1.46 |
| Result against budget, EUR M | -1.07 | -1.50 | -0.17 |
| Cash at the end, EUR M | 4.07 | 3.79 | 4.44 |
| Lowest cash, EUR M | 1.57 | 1.50 | 1.65 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.76 | 1.65 | 1.89 |
| Late supplier deliveries | 51 | 44 | 63 |
| Breakdown hours | 719 | 473 | 948 |
| Preventive maintenance hours | 920 | 880 | 969 |
| Short deliveries | 20 | 13 | 30 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 2 | 0 | 28 |
| Hours waiting for parts | 174 | 3 | 517 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 37.7 | 26.1 | 53.7 |
| Parts rejected on receipt, thousand | 53.0 | 12.4 | 111.2 |
| Nonconformity reports | 159 | 57 | 243 |
| Customer complaints | 119 | 99 | 139 |
| Complaint costs, EUR k | 110 | 88 | 134 |
| Corrective actions closed | 44 | 38 | 49 |
| of which removed a cause | 6 | 2 | 9 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|
| `average-planning` | +9 (11) | +0.3 (7) | +0.6 (6) | +124 (0) | -60 (6) |
| `express` | -191 (0) | +0.9 (7) | +0.8 (8) | +54 (0) | -214 (3) |
| `quote-higher` | -320 (0) | +0.0 (6) | +5.4 (16) | -31 (17) | -131 (4) |
| `hold-prices` | -18 (7) | +1.1 (11) | +3.3 (16) | -29 (18) | +117 (15) |
| `no-overtime` | +92 (13) | -3.5 (1) | -21.7 (0) | +35 (5) | +136 (14) |
| `extra-operators` | -87 (2) | -0.3 (3) | +0.5 (9) | -6 (10) | -73 (7) |
| `no-corrective-actions` | -298 (0) | -1.1 (2) | -3.9 (2) | -27 (17) | -128 (5) |
| `motor-crisis-no-reaction` against `motor-crisis` | -941 (0) | -10.6 (0) | -8.2 (1) | +100 (0) | +362 (18) |
| `motor-crisis-buffered` against `motor-crisis` | +257 (19) | +4.9 (15) | +3.7 (12) | +1,583 (0) | +652 (20) |
| `careless-buyer` | -1 (0) | -0.0 (0) | -0.1 (0) | -2 (1) | +2 (2) |
| `motor-crisis-unread` against `motor-crisis` | -948 (0) | -10.4 (0) | -7.9 (0) | +95 (0) | +385 (19) |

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
| OEM orders on time | 96% | 100% | 91% | 92% | 95% | 96% |
| Own-product orders on time | 89% | 100% | 86% | 73% | 88% | 97% |
| Revenue, EUR M | 29.24 | 30.54 | 29.12 | 28.91 | 29.22 | 29.30 |
| Operating profit, EUR M | 0.90 | 2.41 | 0.52 | 0.85 | 0.88 | 0.94 |
| Lowest cash, EUR M | 1.57 | 1.65 | 1.57 | 1.59 | -1.22 | 1.58 |
| Hours waiting for parts | 174 | 10 | 421 | 134 | 163 | 209 |
| Units scrapped, thousand | 37.7 | 0.0 | 36.7 | 37.4 | 39.1 | 39.4 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
