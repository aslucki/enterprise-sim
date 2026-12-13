# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 96% | 88% | 100% |
| B2B orders on time | 100% | 97% | 100% |
| Own-product orders on time | 89% | 62% | 99% |
| Days late, when late | 11.1 | 2.1 | 37.7 |
| Revenue, EUR M | 29.26 | 28.01 | 30.91 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 71 | 0 | 244 |
| Operating profit, EUR M | 0.91 | 0.47 | 1.54 |
| Profit after 19% CIT, EUR M | 0.74 | 0.38 | 1.25 |
| Result against budget, EUR M | -1.06 | -1.50 | -0.39 |
| Cash at the end, EUR M | 4.11 | 3.75 | 4.56 |
| Lowest cash, EUR M | 1.57 | 1.43 | 1.65 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 1.76 | 1.65 | 1.92 |
| Late supplier deliveries | 50 | 41 | 63 |
| Breakdown hours | 709 | 455 | 955 |
| Preventive maintenance hours | 922 | 885 | 971 |
| Short deliveries | 19 | 13 | 27 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 2 |
| Express and second source, EUR k | 4 | 0 | 37 |
| Hours waiting for parts | 149 | 4 | 491 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 37.0 | 25.0 | 52.6 |
| Parts rejected on receipt, thousand | 44.3 | 15.1 | 96.2 |
| Nonconformity reports | 152 | 62 | 303 |
| Customer complaints | 119 | 100 | 129 |
| Complaint costs, EUR k | 110 | 99 | 121 |
| Corrective actions closed | 44 | 35 | 49 |
| of which removed a cause | 6 | 2 | 12 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|
| `average-planning` | +12 (8) | -0.2 (2) | +0.1 (7) | +122 (0) | -71 (6) |
| `express` | -286 (0) | +0.3 (3) | +0.4 (12) | +98 (0) | -420 (1) |
| `quote-higher` | -333 (0) | -0.3 (5) | +4.3 (16) | -31 (18) | -244 (3) |
| `hold-prices` | -28 (5) | +0.6 (7) | +2.7 (14) | -27 (16) | +32 (12) |
| `no-overtime` | +123 (15) | -3.8 (1) | -21.2 (2) | +36 (5) | +97 (16) |
| `extra-operators` | -76 (4) | -0.3 (2) | +0.8 (10) | -4 (11) | -99 (4) |
| `no-corrective-actions` | -334 (0) | -1.5 (2) | -4.6 (4) | -28 (17) | -258 (1) |
| `motor-crisis-no-reaction` against `motor-crisis` | -1,024 (0) | -12.3 (0) | -10.6 (1) | +85 (0) | +399 (19) |
| `motor-crisis-buffered` against `motor-crisis` | +151 (18) | +2.9 (13) | +1.3 (9) | +1,584 (0) | +571 (20) |

- `average-planning`: Baseline, buying parts by the annual average instead of the forecast.
- `express`: Baseline, also paying for express transport when a part would otherwise run out.
- `quote-higher`: Baseline, quoting 5% above the list price: more margin on each order, fewer orders.
- `hold-prices`: Baseline, refusing every yearly price reduction: customers move part of their volume elsewhere.
- `no-overtime`: Baseline, with nobody asked to work overtime.
- `extra-operators`: Baseline, employing more operators than usual to cover absences and leavers.
- `no-corrective-actions`: Baseline, with nobody looking for causes: defects are sorted out and written off, and the reasons stay.
- `motor-crisis-no-reaction`: The motor crisis without turning to the second supplier.
- `motor-crisis-buffered`: The same crisis for a company that keeps six weeks of safety stock for parts instead of two.

## Other circumstances

Averages of the main measures when the world is different.

| Measure | `baseline` | `calm` | `motor-crisis` | `labour-shortage` | `tight-cash` | `l2-no-jams` |
|---|--:|--:|--:|--:|--:|--:|
| OEM orders on time | 96% | 100% | 93% | 93% | 96% | 96% |
| Own-product orders on time | 89% | 100% | 88% | 74% | 89% | 98% |
| Revenue, EUR M | 29.26 | 30.54 | 29.19 | 28.92 | 29.24 | 29.32 |
| Operating profit, EUR M | 0.91 | 2.41 | 0.59 | 0.85 | 0.89 | 0.95 |
| Lowest cash, EUR M | 1.57 | 1.65 | 1.57 | 1.59 | -1.23 | 1.57 |
| Hours waiting for parts | 149 | 11 | 322 | 116 | 152 | 207 |
| Units scrapped, thousand | 37.0 | 0.0 | 37.5 | 37.3 | 37.5 | 38.3 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
