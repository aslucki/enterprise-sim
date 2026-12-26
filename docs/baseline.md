# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 95% | 83% | 100% |
| B2B orders on time | 100% | 98% | 100% |
| Own-product orders on time | 88% | 75% | 97% |
| Days late, when late | 5.7 | 1.9 | 20.3 |
| Revenue, EUR M | 29.29 | 28.01 | 30.92 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 79 | 0 | 295 |
| Operating profit, EUR M | 0.90 | 0.51 | 1.68 |
| Cost of holding stock, EUR k | 287 | 270 | 300 |
| Profit after holding cost, EUR M | 0.62 | 0.23 | 1.40 |
| Profit after 19% CIT, EUR M | 0.73 | 0.42 | 1.36 |
| Result against budget, EUR M | -1.07 | -1.46 | -0.29 |
| Cash at the end, EUR M | 4.15 | 3.77 | 4.86 |
| Lowest cash, EUR M | 1.60 | 1.44 | 1.83 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.90 | 1.79 | 1.99 |
| Late supplier deliveries | 50 | 41 | 60 |
| Breakdown hours | 762 | 506 | 1039 |
| Preventive maintenance hours | 922 | 875 | 967 |
| Short deliveries | 19 | 10 | 28 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 2 | 0 | 10 |
| Hours waiting for parts | 139 | 0 | 395 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 40.0 | 27.4 | 57.8 |
| Parts rejected on receipt, thousand | 41.3 | 10.7 | 93.4 |
| Nonconformity reports | 165 | 75 | 278 |
| Customer complaints | 119 | 104 | 132 |
| Complaint costs, EUR k | 110 | 93 | 127 |
| Corrective actions closed | 45 | 38 | 49 |
| of which removed a cause | 6 | 1 | 11 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | After holding cost, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|--:|
| `average-planning` | +14 (10) | -7 (8) | +0.3 (7) | -0.7 (7) | +139 (0) | -91 (7) |
| `express` | -133 (1) | -142 (1) | +0.9 (11) | -0.2 (10) | +59 (1) | -243 (3) |
| `quote-higher` | -288 (1) | -286 (1) | +1.4 (11) | +3.9 (11) | -18 (17) | -150 (4) |
| `hold-prices` | +10 (8) | +12 (8) | +1.7 (12) | +1.5 (10) | -19 (15) | +98 (17) |
| `no-overtime` | +51 (11) | +45 (11) | -6.0 (2) | -17.4 (0) | +43 (9) | +80 (13) |
| `extra-operators` | +6 (11) | +6 (11) | +1.5 (14) | +2.5 (12) | -4 (9) | -36 (10) |
| `no-corrective-actions` | -272 (1) | -268 (1) | -0.8 (7) | -2.8 (6) | -25 (17) | -102 (4) |
| `motor-crisis-no-reaction` against `motor-crisis` | -886 (0) | -899 (0) | -9.1 (0) | -6.3 (2) | +85 (0) | +427 (18) |
| `motor-crisis-buffered` against `motor-crisis` | +257 (20) | +19 (9) | +5.8 (17) | +4.7 (17) | +1,583 (0) | -1,240 (0) |
| `careless-buyer` | +0 (0) | +0 (0) | +0.0 (0) | +0.0 (0) | +0 (0) | +0 (0) |
| `motor-crisis-unread` against `motor-crisis` | -894 (0) | -906 (0) | -9.8 (0) | -7.2 (0) | +81 (1) | +448 (19) |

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
| OEM orders on time | 95% | 100% | 91% | 91% | 96% | 97% |
| Own-product orders on time | 88% | 94% | 85% | 80% | 87% | 93% |
| Revenue, EUR M | 29.29 | 30.56 | 29.14 | 29.00 | 29.30 | 29.32 |
| Operating profit, EUR M | 0.90 | 2.41 | 0.55 | 0.91 | 0.94 | 0.95 |
| Lowest cash, EUR M | 1.60 | 1.65 | 1.60 | 1.63 | -1.19 | 1.61 |
| Hours waiting for parts | 139 | 9 | 464 | 112 | 145 | 177 |
| Units scrapped, thousand | 40.0 | 0.0 | 38.3 | 37.7 | 39.0 | 38.1 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
