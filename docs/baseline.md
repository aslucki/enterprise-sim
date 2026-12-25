# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 87% | 76% | 95% |
| B2B orders on time | 100% | 98% | 100% |
| Own-product orders on time | 79% | 62% | 93% |
| Days late, when late | 9.2 | 2.1 | 28.6 |
| Revenue, EUR M | 29.21 | 28.01 | 30.84 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 157 | 28 | 393 |
| Operating profit, EUR M | 0.79 | 0.34 | 1.46 |
| Cost of holding stock, EUR k | 265 | 246 | 284 |
| Profit after holding cost, EUR M | 0.53 | 0.09 | 1.19 |
| Profit after 19% CIT, EUR M | 0.64 | 0.28 | 1.18 |
| Result against budget, EUR M | -1.18 | -1.63 | -0.51 |
| Cash at the end, EUR M | 4.04 | 3.44 | 4.43 |
| Lowest cash, EUR M | 1.57 | 1.44 | 1.65 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.76 | 1.63 | 1.89 |
| Late supplier deliveries | 49 | 41 | 54 |
| Breakdown hours | 729 | 416 | 981 |
| Preventive maintenance hours | 923 | 887 | 973 |
| Short deliveries | 18 | 10 | 28 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 1 | 0 | 8 |
| Hours waiting for parts | 157 | 23 | 468 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 38.9 | 26.6 | 56.7 |
| Parts rejected on receipt, thousand | 42.4 | 7.0 | 91.6 |
| Nonconformity reports | 159 | 87 | 236 |
| Customer complaints | 120 | 98 | 129 |
| Complaint costs, EUR k | 112 | 99 | 123 |
| Corrective actions closed | 45 | 39 | 51 |
| of which removed a cause | 6 | 2 | 10 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | After holding cost, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|--:|
| `average-planning` | +39 (11) | +21 (10) | +1.9 (12) | -0.6 (10) | +122 (1) | -43 (9) |
| `express` | -158 (2) | -167 (2) | +1.2 (12) | +0.4 (11) | +61 (0) | -245 (3) |
| `quote-higher` | -328 (0) | -323 (0) | +1.3 (9) | +6.4 (15) | -32 (17) | -256 (3) |
| `hold-prices` | +16 (9) | +20 (10) | +2.9 (16) | +3.0 (14) | -29 (20) | +7 (11) |
| `no-overtime` | +11 (11) | +3 (11) | -7.5 (4) | -20.1 (0) | +53 (4) | +22 (12) |
| `extra-operators` | -55 (5) | -55 (5) | +1.0 (11) | +1.8 (12) | +1 (8) | -121 (6) |
| `no-corrective-actions` | -296 (1) | -293 (1) | -1.6 (7) | -4.9 (5) | -19 (15) | -192 (3) |
| `motor-crisis-no-reaction` against `motor-crisis` | -894 (1) | -909 (1) | -8.5 (5) | -7.8 (3) | +95 (0) | +459 (19) |
| `motor-crisis-buffered` against `motor-crisis` | +321 (18) | +85 (10) | +5.1 (15) | +5.2 (13) | +1,566 (0) | -1,033 (0) |
| `careless-buyer` | +0 (1) | +0 (1) | +0.3 (2) | -0.1 (1) | -0 (1) | +11 (1) |
| `motor-crisis-unread` against `motor-crisis` | -911 (1) | -925 (1) | -10.3 (1) | -6.6 (1) | +91 (1) | +428 (19) |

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
| OEM orders on time | 87% | 94% | 84% | 83% | 88% | 91% |
| Own-product orders on time | 79% | 94% | 77% | 66% | 79% | 91% |
| Revenue, EUR M | 29.21 | 30.54 | 28.96 | 28.89 | 29.22 | 29.25 |
| Operating profit, EUR M | 0.79 | 2.40 | 0.38 | 0.76 | 0.82 | 0.86 |
| Lowest cash, EUR M | 1.57 | 1.65 | 1.57 | 1.57 | -1.23 | 1.56 |
| Hours waiting for parts | 157 | 11 | 490 | 108 | 147 | 167 |
| Units scrapped, thousand | 38.9 | 0.0 | 39.4 | 40.8 | 38.6 | 37.6 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
