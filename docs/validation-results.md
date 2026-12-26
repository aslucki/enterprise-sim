# Validation results

Written by `uv run opslab validate`. What was tested and what it means: [validation.md](validation.md).

| Test | Verdict |
|---|---|
| K1. Stock adds up | pass |
| K2. Maintenance matches its formula | pass |
| T1. Lateness near full load | pass |
| T2. A supply stop | inconclusive |
| T3. Stock hides defects | fail |
| T4. Growth and cash | fail |
| T5. Wrong stock records | pass |
| T6. Batch size | fail |

## K1. Stock adds up: pass

Seeds 301 to 330.

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| within 2% for every product and seed | 0.02 | pass |

| Product | Sampled | From the log | Worst gap |
|---|---|---|---|
| HFA | 43,711 | 43,711 | 0.00% |
| SAM | 11,271 | 11,271 | 0.00% |
| TLA | 12,008 | 12,008 | 0.00% |
| SOL | 12,353 | 12,353 | 0.00% |
| LAC | 2,859 | 2,859 | 0.00% |
| GMU | 5,626 | 5,626 | 0.00% |
| HD-LA | 2,198 | 2,198 | 0.00% |
| HD-GM | 2,675 | 2,675 | 0.00% |

## K2. Maintenance matches its formula: pass

Seeds 301 to 330.

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| hours lost within 10% of the formula at every level | 0.0645 | pass |
| lowest level within one step of the formula's | 1.5 | pass |

| Service interval factor | Hours lost per running hour | Formula | Gap |
|---|---|---|---|
| 0.5 | 0.2125 | 0.2124 | +0.0% |
| 1 | 0.1561 | 0.1552 | +0.6% |
| 1.5 | 0.1466 | 0.1448 | +1.2% |
| 2 | 0.1513 | 0.1475 | +2.5% |
| 3 | 0.1653 | 0.1674 | -1.3% |
| 4 | 0.1883 | 0.1952 | -3.5% |

## T1. Lateness near full load: pass

Seeds 301 to 360 (doubled once).

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: lateness gained from 90 to 95% load is 3 times that from 80 to 85% | 0.00151 (0.000574 to 0.00244) | pass |
| b: long stoppages give 1.5 times the lateness of short ones | 0.324 (0.23 to 0.419) | pass |
| c: control, no lateness up to 95% load | 0.05 (0.05 to 0.05) | pass |
| value: the OEM fails 5 points of load or more from Kingman's figure | 0.0382 (0.0375 to 0.0388) | pass |
| robust, stoppages x0.5: steeper near full load | 0.0037 (0.000181 to 0.00721) | pass |
| robust, stoppages x0.5: long worse than short | 0.112 (0.062 to 0.162) | pass |
| robust, stoppages x1.5: steeper near full load | 0.00476 (0.00173 to 0.0078) | pass |
| robust, stoppages x1.5: long worse than short | 0.441 (0.335 to 0.547) | pass |

| Mean days late at load | 80% | 85% | 90% | 95% |
|---|---|---|---|---|
| short | 0.00 | 0.00 | 0.00 | 0.00 |
| long | 0.02 | 0.03 | 0.11 | 0.54 |
| none | 0.00 | 0.00 | 0.00 | 0.00 |

| Line | Load at demand x0.70 | at x1.25 | OEM fails at | Kingman |
|---|---|---|---|---|
| L1 | 66% | 100% | 99% | 91% |
| L2 | 67% | 100% | 100% | 91% |
| L3 | 66% | 100% | 100% | 91% |
| L4 | 60% | 100% | no OEM product | - |

## T2. A supply stop: inconclusive

Seeds 301 to 360 (doubled once).

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: the first line stops within 3 working days of stock over daily use | 2.46 (2.33 to 2.59) | pass |
| b: stops shorter than the cover change OEM on time by under 1 point | 0.01 (0.01 to 0.01) | pass |
| c: recovery within 30% of line time lost over spare line time | -0.0098 (-0.031 to 0.0114) | inconclusive |
| d: two of the five parts we spend least on are in the upper half by harm | 0.25 (0.137 to 0.363) | pass |
| e: control, twelve weeks of stock and a 4-week stop does nothing | 0.01 (0.01 to 0.01) | pass |
| value: recovery differs from the calculation by over 30% | 0.0098 (-0.0114 to 0.031) | inconclusive |
| robust, stop x0.5: the longer stop adds more lateness | 312 (295 to 329) | pass |
| robust, stop x1.5: the longer stop adds more lateness | 2.14e+03 (2.1e+03 to 2.18e+03) | pass |

| Stock cover at the stop, working days | First line stands after | Recovery, weeks | Calculated |
|---|---|---|---|
| 13.2 | 12.8 | 13.4 | 19.4 |

| Motor stop, weeks | OEM on time | Added late order-days | Recovery, weeks | Calculated |
|---|---|---|---|---|
| 0 | 100% | 0 | - | - |
| 1 | 100% | 0 | 0.0 | 0.4 |
| 2 | 100% | 0 | 0.0 | 0.4 |
| 3 | 100% | 0 | 0.0 | 2.0 |
| 4 | 96% | 10 | 4.2 | 7.9 |
| 6 | 84% | 312 | 13.4 | 19.4 |
| 8 | 72% | 1,490 | 22.1 | 31.8 |
| 9.0 | 69% | 2,451 | 21.9 | 37.9 |

| Part stopped 4 weeks (worst ten) | Spend a year, EUR k | Added late order-days |
|---|---|---|
| bearing-set | 422 | 775 |
| housing-diecast | 2,096 | 100 |
| gears-steel | 1,898 | 93 |
| microswitch | 342 | 67 |
| tube-aluminium | 528 | 60 |
| harness | 1,188 | 36 |
| lamination-stack | 1,081 | 36 |
| magnet-set | 1,479 | 26 |
| spring | 80 | 23 |
| gears-plastic | 900 | 21 |

Five cheapest parts by spend: spring, seal-kit, retail-pack, plunger, microswitch.

## T3. Stock hides defects: fail

Seeds 301 to 360 (doubled once).

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: a day more of age at shipment adds 0.8 to 1.2 days to the complaint | -0.103 (-0.154 to -0.053) | fail |
| b: three times the stock, more bad units delivered per cause | 0.167 (0.11 to 0.224) | pass |
| b: by as much as removed causes living longer would give, within half | -0.0917 (-0.134 to -0.0492) | fail |
| c: control, causes the end test sees show no such rise | 0.0837 (-0.024 to 0.191) | inconclusive |
| robust, causes x0.5: more stock, more bad units | 0.172 (0.108 to 0.235) | pass |
| robust, causes x1.5: more stock, more bad units | 0.126 (0.0655 to 0.187) | pass |

| Finished stock | Days of stock | Days to complaint | Bad units per cause | Causes removed | Profit after holding, EUR k (hidden) | (seen by the end test) |
|---|---|---|---|---|---|---|
| x0.5 | 9.8 | 32.3 | 2,374 | 4.6 | 1,146 | 1,363 |
| x1 | 13.8 | 37.6 | 2,627 | 4.4 | 1,099 | 1,325 |
| x2 | 21.9 | 47.4 | 2,910 | 4.0 | 1,013 | 1,243 |
| x3 | 29.9 | 57.3 | 3,019 | 3.8 | 939 | 1,167 |

Left out, no cause active in the months measured: 1 of 60 seeds.

## T4. Growth and cash: fail

Seeds 301 to 360 (doubled once).

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: growth over 3 months, less cash but more profit for 2 months | -0.167 (-0.289 to -0.0439) | fail |
| a: growth over 6 months, less cash but more profit for 2 months | -0.167 (-0.298 to -0.035) | fail |
| a: growth over 9 months, less cash but more profit for 2 months | -0.183 (-0.314 to -0.0532) | fail |
| b: the largest gap is within 25% of the calculation | -0.485 (-0.581 to -0.389) | fail |
| c: faster growth, deeper gap (3 against 6 months) | 3.73e+04 (3.53e+04 to 3.92e+04) | pass |
| c: faster growth, deeper gap (6 against 9 months) | 1.22e+04 (1.06e+04 to 1.37e+04) | pass |
| d: scarce cash costs 3 points of OEM on time | 0.0804 (0.0736 to 0.0872) | pass |
| e: control, no payment postponed with ample cash | 0.5 (0.5 to 0.5) | pass |
| value: scarce cash costs OEM deliveries, which the calculation cannot say | 0.11 (0.104 to 0.117) | pass |
| robust, growth x0.5: less cash for a while | 3.46e+04 (3.26e+04 to 3.66e+04) | pass |
| robust, growth x1.5: less cash for a while | 1.08e+05 (1.04e+05 to 1.11e+05) | pass |

| Growth over | Largest cash gap, EUR k | Calculated, EUR k | Months with less cash, more profit | OEM on time |
|---|---|---|---|---|
| 3 months | 72 | 123 | 1.3 | 100% |
| 6 months | 35 | 68 | 1.3 | 100% |
| 9 months | 22 | 45 | 1.3 | 100% |

| Cash | OEM on time, flat | OEM on time, growing | Payments postponed, growing |
|---|---|---|---|
| ample | 100% | 100% | 0 |
| scarce | 88% | 89% | 16 |

## T5. Wrong stock records: pass

Seeds 301 to 330.

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: at 5% loss shortages start within 25% of safety days over loss rate | 0.117 (0.066 to 0.167) | pass |
| a: the same at 10% loss | 0.009 (0.00786 to 0.0101) | pass |
| a: at 1% loss no shortage within the year | 0.5 (0.5 to 0.5) | pass |
| b: 70% of the added standing is for parts the records show | 0.225 (0.217 to 0.233) | pass |
| c: monthly counting removes 70% of it | 0.286 (0.281 to 0.29) | pass |
| d: control, the same losses recorded at once do at most 20% of the harm | 0.199 (0.198 to 0.2) | pass |
| robust, loss 5%: it adds standing | 21.1 (18.4 to 23.8) | pass |
| robust, loss 5%: counting helps | 21.1 (18.4 to 23.8) | pass |
| robust, loss 15%: it adds standing | 208 (205 to 211) | pass |
| robust, loss 15%: counting helps | 188 (184 to 191) | pass |

| Records | Counted | Line-days standing for parts | of them shown in stock | OEM on time |
|---|---|---|---|---|
| 0% lost | never | 0 | 0 | 100% |
| 0% lost | quarterly | 0 | 0 | 100% |
| 0% lost | monthly | 0 | 0 | 100% |
| 1% lost | never | 0 | 0 | 100% |
| 1% lost | quarterly | 0 | 0 | 100% |
| 1% lost | monthly | 0 | 0 | 100% |
| 2% lost | never | 0 | 0 | 100% |
| 2% lost | quarterly | 0 | 0 | 100% |
| 2% lost | monthly | 0 | 0 | 100% |
| 5% lost | never | 21 | 18 | 100% |
| 5% lost | quarterly | 0 | 0 | 100% |
| 5% lost | monthly | 0 | 0 | 100% |
| 10% lost | never | 138 | 128 | 100% |
| 10% lost | quarterly | 33 | 28 | 100% |
| 10% lost | monthly | 2 | 1 | 100% |
| 1% of receipts booked wrong | never | 0 | 0 | 100% |
| 2% of receipts booked wrong | never | 0 | 0 | 100% |
| 5% of receipts booked wrong | never | 0 | 0 | 100% |
| 10% lost and recorded | never | 0 | - | 100% |

## T6. Batch size: fail

Seeds 301 to 330.

| Criterion (met when the margin is above 0) | Margin, 95% interval | Verdict |
|---|---|---|
| a: L2, the best batch is inside the range and both ends 25% worse | -1 (-1 to -1) | fail |
| b: L2, a longer changeover never moves the best batch down | 1 | pass |
| a: L3, the best batch is inside the range and both ends 25% worse | -1 (-1 to -1) | fail |
| b: L3, a longer changeover never moves the best batch down | 1 | pass |
| a: L4, the best batch is inside the range and both ends 25% worse | -1 (-1 to -1) | fail |
| b: L4, a longer changeover never moves the best batch down | 1 | pass |
| c: control, changeover time does not affect L1 | 0.05 | pass |
| c: control, with no changeover the smallest batch is best | 0.05 | pass |
| value: the best batch differs from Karmarkar's on some line | 2.5 | pass |
| robust, changeover 1 h: both ends worse than the middle | 0 (0 to 0) | fail |
| robust, changeover 3 h: both ends worse than the middle | 0 (0 to 0) | fail |

| Line | Changeover, h | 0.1 d | 0.25 d | 0.5 d | 1 d | 2 d | 4 d | Best | Karmarkar |
|---|---|---|---|---|---|---|---|---|---|
| L1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L1 | 1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L1 | 2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L1 | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L1 | 4 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L2 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 0.1 |
| L2 | 1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 1 |
| L2 | 2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 2 |
| L2 | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 2 |
| L2 | 4 | 0.13 | 0.02 | 0.00 | 0.00 | 0.00 | 0.02 | 0.5 | 4 |
| L3 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L3 | 1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 1 |
| L3 | 2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 2 |
| L3 | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 4 |
| L3 | 4 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.01 | 0.1 | 4 |
| L4 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.1 |
| L4 | 1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 0.5 |
| L4 | 2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 1 |
| L4 | 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.1 | 2 |
| L4 | 4 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.25 | 2 |

| Changeover hours at 2 h | 0.1 d | 0.25 d | 0.5 d | 1 d | 2 d | 4 d |
|---|---|---|---|---|---|---|
| L1 | 0 | 0 | 0 | 0 | 0 | 0 |
| L2 | 292 | 284 | 265 | 175 | 92 | 46 |
| L3 | 246 | 238 | 215 | 168 | 114 | 62 |
| L4 | 280 | 272 | 237 | 179 | 119 | 68 |
