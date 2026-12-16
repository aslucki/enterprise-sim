# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 88% | 78% | 97% |
| B2B orders on time | 100% | 98% | 100% |
| Own-product orders on time | 80% | 63% | 93% |
| Days late, when late | 8.3 | 1.9 | 23.7 |
| Revenue, EUR M | 29.24 | 28.01 | 30.91 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 145 | 15 | 445 |
| Operating profit, EUR M | 0.82 | 0.38 | 1.48 |
| Profit after 19% CIT, EUR M | 0.66 | 0.31 | 1.20 |
| Result against budget, EUR M | -1.15 | -1.59 | -0.49 |
| Cash at the end, EUR M | 4.00 | 3.50 | 4.35 |
| Lowest cash, EUR M | 1.57 | 1.44 | 1.65 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.75 | 1.64 | 1.84 |
| Late supplier deliveries | 50 | 44 | 63 |
| Breakdown hours | 721 | 436 | 915 |
| Preventive maintenance hours | 924 | 887 | 973 |
| Short deliveries | 19 | 10 | 27 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 3 | 0 | 39 |
| Hours waiting for parts | 130 | 6 | 416 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 39.8 | 25.4 | 57.8 |
| Parts rejected on receipt, thousand | 44.7 | 11.4 | 83.2 |
| Nonconformity reports | 159 | 93 | 270 |
| Customer complaints | 121 | 104 | 134 |
| Complaint costs, EUR k | 112 | 91 | 129 |
| Corrective actions closed | 45 | 40 | 53 |
| of which removed a cause | 6 | 1 | 10 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|
| `average-planning` | -25 (8) | +0.2 (12) | -0.8 (11) | +132 (0) | +12 (12) |
| `express` | -179 (1) | +0.8 (9) | +1.4 (13) | +62 (0) | -203 (4) |
| `quote-higher` | -283 (0) | +0.4 (9) | +5.8 (15) | -30 (19) | -188 (7) |
| `hold-prices` | -27 (7) | +2.0 (12) | +1.1 (13) | -26 (18) | +74 (14) |
| `no-overtime` | +47 (14) | -6.6 (2) | -20.5 (0) | +55 (6) | +127 (14) |
| `extra-operators` | -70 (4) | +0.7 (8) | +0.5 (9) | +7 (7) | -48 (6) |
| `no-corrective-actions` | -330 (1) | -2.3 (5) | -6.0 (1) | -10 (13) | -134 (7) |
| `motor-crisis-no-reaction` against `motor-crisis` | -900 (0) | -9.0 (0) | -9.2 (2) | +104 (0) | +406 (19) |
| `motor-crisis-buffered` against `motor-crisis` | +285 (17) | +4.4 (14) | +4.0 (13) | +1,571 (0) | +685 (19) |
| `careless-buyer` | +5 (2) | +0.2 (1) | +0.0 (1) | -1 (1) | +16 (2) |
| `motor-crisis-unread` against `motor-crisis` | -914 (0) | -9.6 (1) | -6.6 (1) | +98 (0) | +371 (19) |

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
| OEM orders on time | 88% | 94% | 84% | 84% | 89% | 90% |
| Own-product orders on time | 80% | 94% | 77% | 67% | 78% | 91% |
| Revenue, EUR M | 29.24 | 30.54 | 29.01 | 28.83 | 29.16 | 29.28 |
| Operating profit, EUR M | 0.82 | 2.40 | 0.39 | 0.72 | 0.80 | 0.88 |
| Lowest cash, EUR M | 1.57 | 1.65 | 1.57 | 1.57 | -1.23 | 1.56 |
| Hours waiting for parts | 130 | 11 | 448 | 114 | 137 | 183 |
| Units scrapped, thousand | 39.8 | 0.0 | 41.8 | 40.0 | 38.7 | 37.1 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
