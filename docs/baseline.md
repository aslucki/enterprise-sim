# Baseline

Written by `uv run opslab baseline`; do not edit. Run it again after a change to the simulation or the
company. Every figure comes from 20 simulated runs of 1 March to 30 November 2026,
without ERPNext. The first two months are left out as start-up. All company data is invented.

## The company as it is run today

The `baseline` scenario. Lowest and highest show how much luck alone moves a figure.

| Measure | Average | Lowest | Highest |
|---|--:|--:|--:|
| OEM orders on time | 98% | 94% | 100% |
| B2B orders on time | 100% | 99% | 100% |
| Own-product orders on time | 92% | 74% | 98% |
| Days late, when late | 3.2 | 1.7 | 13.5 |
| Revenue, EUR M | 29.32 | 28.05 | 30.91 |
| Prices against list | 99.2% | 99.0% | 99.4% |
| Quotations sent | 108 | 104 | 111 |
| Quotations won | 36% | 25% | 47% |
| Late penalties, EUR k | 26 | 0 | 109 |
| Operating profit, EUR M | 1.00 | 0.54 | 1.71 |
| Cost of holding stock, EUR k | 312 | 292 | 326 |
| Profit after holding cost, EUR M | 0.68 | 0.23 | 1.40 |
| Profit after 19% CIT, EUR M | 0.81 | 0.44 | 1.39 |
| Result against budget, EUR M | -0.98 | -1.43 | -0.26 |
| Cash at the end, EUR M | 4.19 | 3.73 | 4.77 |
| Lowest cash, EUR M | 1.63 | 1.44 | 1.91 |
| Overdraft interest, EUR k | 0 | 0 | 0 |
| Supplier payments postponed | 0 | 0 | 0 |
| Average month-end stock, EUR M | 2.07 | 1.94 | 2.16 |
| Late supplier deliveries | 50 | 41 | 63 |
| Breakdown hours | 738 | 504 | 906 |
| Preventive maintenance hours | 920 | 885 | 965 |
| Short deliveries | 20 | 13 | 28 |
| Deliveries expedited | 0 | 0 | 0 |
| Orders to second suppliers | 0 | 0 | 1 |
| Express and second source, EUR k | 1 | 0 | 8 |
| Hours waiting for parts | 147 | 44 | 397 |
| Line positions filled | 92.9% | 91.1% | 94.4% |
| with overtime | 98.2% | 96.7% | 99.0% |
| Overtime cost, EUR k | 334 | 280 | 375 |
| People who left | 26 | 19 | 36 |
| People hired | 25 | 15 | 35 |
| Units scrapped, thousand | 37.6 | 25.4 | 51.4 |
| Parts rejected on receipt, thousand | 42.9 | 12.2 | 104.9 |
| Nonconformity reports | 152 | 65 | 258 |
| Customer complaints | 119 | 104 | 130 |
| Complaint costs, EUR k | 110 | 94 | 125 |
| Corrective actions closed | 45 | 41 | 53 |
| of which removed a cause | 7 | 1 | 11 |

## What a decision changes

Each choice is run with the same seeds as what it is compared with, so both meet the same orders, breakdowns
and absences. A figure is the average difference; in brackets, the runs in which it came out better.
A difference that helps in only about half of the runs is not distinguishable from luck.

| Choice | Profit, EUR k | After holding cost, EUR k | OEM on time, points | Own on time, points | Stock, EUR k | Cash, EUR k |
|---|--:|--:|--:|--:|--:|--:|
| `average-planning` | +6 (12) | -11 (8) | +0.3 (7) | +0.0 (9) | +114 (2) | -31 (8) |
| `express` | -217 (0) | -226 (0) | +0.0 (5) | +0.2 (10) | +60 (1) | -333 (0) |
| `quote-higher` | -336 (0) | -332 (0) | +0.1 (6) | +1.6 (12) | -24 (16) | -188 (3) |
| `hold-prices` | -52 (6) | -48 (6) | +0.9 (8) | +1.4 (11) | -28 (17) | +98 (15) |
| `no-overtime` | +125 (15) | +125 (15) | -3.6 (1) | -11.2 (1) | +2 (11) | +136 (15) |
| `extra-operators` | -37 (5) | -37 (5) | +0.3 (7) | +1.0 (11) | -3 (13) | -65 (5) |
| `no-corrective-actions` | -286 (1) | -281 (1) | -0.5 (4) | -1.2 (10) | -39 (18) | -132 (3) |
| `motor-crisis-no-reaction` against `motor-crisis` | -849 (0) | -857 (0) | -11.5 (0) | -5.7 (1) | +52 (1) | +535 (18) |
| `motor-crisis-buffered` against `motor-crisis` | +163 (18) | -76 (5) | +3.3 (13) | +1.0 (13) | +1,585 (0) | -1,265 (0) |
| `careless-buyer` | -1 (0) | -1 (0) | +0.0 (0) | -0.1 (0) | +0 (0) | +2 (1) |
| `motor-crisis-unread` against `motor-crisis` | -841 (0) | -849 (0) | -11.3 (0) | -6.5 (0) | +55 (1) | +543 (19) |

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
| OEM orders on time | 98% | 100% | 95% | 95% | 97% | 99% |
| Own-product orders on time | 92% | 94% | 91% | 84% | 92% | 95% |
| Revenue, EUR M | 29.32 | 30.55 | 29.24 | 29.11 | 29.32 | 29.35 |
| Operating profit, EUR M | 1.00 | 2.41 | 0.67 | 1.03 | 0.98 | 1.01 |
| Lowest cash, EUR M | 1.63 | 1.65 | 1.63 | 1.65 | -1.17 | 1.63 |
| Hours waiting for parts | 147 | 9 | 446 | 107 | 161 | 191 |
| Units scrapped, thousand | 37.6 | 0.0 | 38.3 | 36.8 | 37.6 | 38.9 |

- `calm`: Nothing goes wrong. Demand still varies a little. The reference for what disruptions cost.
- `motor-crisis`: The baseline year, and the only motor supplier stops delivering for two months from September.
- `labour-shortage`: Baseline in a tight labour market: more people leave and successors take longer to find.
- `tight-cash`: Baseline, starting the year with little cash and a small overdraft, so that its limit is felt.
- `l2-no-jams`: The baseline year if the gear motor line ran with no uneven times and no jams: what they cost over a year.

## Judging a new way of deciding

Run it under the same seeds as the baseline and report the difference and the number of runs it won, as
above. Profit alone is not enough: a change that earns more by delivering late to the OEM, or by running
cash down, has to show it.
