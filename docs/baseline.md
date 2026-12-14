# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 95% | 89% | 99% |
| B2B orders on time | 100% | 99% | 100% |
| Own-product orders on time | 88% | 63% | 100% |
| Days late, when late | 11.8 | 2.0 | 40.7 |
| Revenue, EUR M | 29.23 | 28.01 | 31.21 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 80 | 6 | 265 |
| Operating profit, EUR M | 0.89 | 0.52 | 1.73 |
| Profit after 19% CIT, EUR M | 0.72 | 0.42 | 1.40 |
| Result against budget, EUR M | -1.09 | -1.45 | -0.24 |
| Cash at the end, EUR M | 4.06 | 3.53 | 4.62 |
| Lowest cash, EUR M | 1.58 | 1.47 | 1.65 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.76 | 1.64 | 1.91 |
| Late supplier deliveries | 50 | 41 | 63 |
| Breakdown hours | 739 | 486 | 952 |
| Preventive maintenance hours | 922 | 888 | 964 |
| Short deliveries | 19 | 13 | 27 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 1 | 0 | 9 |
| Hours waiting for parts | 161 | 0 | 454 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 38.5 | 28.4 | 51.6 |
| Parts rejected on receipt, thousand | 50.1 | 4.9 | 104.9 |
| Nonconformity reports | 165 | 78 | 247 |
| Customer complaints | 119 | 91 | 137 |
| Complaint costs, EUR k | 110 | 87 | 127 |
| Corrective actions closed | 46 | 35 | 55 |
| of which removed a cause | 6 | 2 | 10 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|
| `average-planning` | +22 (13) | +0.5 (6) | +0.8 (11) | +123 (0) | -38 (6) |
| `express` | -145 (0) | +1.0 (11) | +1.8 (10) | +57 (0) | -206 (5) |
| `quote-higher` | -299 (0) | +0.5 (10) | +6.2 (17) | -31 (18) | -147 (6) |
| `hold-prices` | +9 (7) | +1.5 (13) | +4.2 (16) | -28 (18) | +88 (13) |
| `no-overtime` | +128 (15) | -3.0 (1) | -21.2 (0) | +44 (7) | +132 (16) |
| `extra-operators` | -70 (3) | +0.3 (8) | +1.6 (14) | -10 (12) | -51 (8) |
| `no-corrective-actions` | -290 (1) | -0.7 (5) | -4.0 (4) | -28 (17) | -191 (4) |
| `motor-crisis-no-reaction` against `motor-crisis` | -938 (0) | -10.1 (0) | -6.7 (2) | +91 (0) | +307 (17) |
| `motor-crisis-buffered` against `motor-crisis` | +271 (20) | +5.4 (15) | +4.4 (14) | +1,572 (0) | +596 (17) |
| `careless-buyer` | +2 (1) | +0.0 (1) | -0.1 (0) | +0 (0) | +18 (1) |
| `motor-crisis-unread` against `motor-crisis` | -938 (0) | -10.0 (0) | -7.5 (3) | +87 (0) | +337 (17) |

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
| OEM orders on time | 95% | 100% | 90% | 93% | 96% | 96% |
| Own-product orders on time | 88% | 100% | 85% | 75% | 88% | 98% |
| Revenue, EUR M | 29.23 | 30.54 | 29.03 | 28.91 | 29.23 | 29.31 |
| Operating profit, EUR M | 0.89 | 2.41 | 0.49 | 0.85 | 0.88 | 0.94 |
| Lowest cash, EUR M | 1.58 | 1.65 | 1.58 | 1.59 | -1.22 | 1.58 |
| Hours waiting for parts | 161 | 10 | 472 | 122 | 164 | 198 |
| Units scrapped, thousand | 38.5 | 0.0 | 37.3 | 38.0 | 39.8 | 39.9 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
