# Does the simulated company behave like a company?

Three checks on a simulated year, 1 March to 30 November, 30 seeds, each compared with the `baseline` year on the
same seeds. Predictions were written down before the runs.

    uv run python -m opslab.validation.behaviour

## The books add up

Each department's events are checked against what another department holds: part stock against receipts and
consumption, finished goods against production and shipments, orders received against shipped, cancelled and open,
and cash against what was booked. Over 240 runs the largest gap in every one of the four was zero.

## Trouble has the expected effects

| Circumstance | What was expected to change | Result (change against baseline) |
|---|---|---|
| Demand 20% higher | revenue, penalties and breakdown hours up, own-brand on time down | all four; own-brand on time -47 points |
| Breakdowns twice as often | breakdown hours up, own-brand on time down | both; +645 hours, -10 points |
| Motor supplier stops | waiting hours, penalties and urgency cost up, OEM on time and profit down | all five; OEM on time -4 points, profit -EUR 0.36M |
| Tight labour market | leavers up, posts filled and own-brand on time down | all three |
| Little cash | lowest cash down, interest and postponed payments up | all three |
| Nothing goes wrong | own-brand on time and profit up; waiting, scrap and complaints down | all five |
| Nobody looks for causes | scrap and complaints up, profit down | all three |

All 25 predicted changes went the predicted way, with a 95% interval clear of zero.

Ten things were also predicted to stay as they were (within 5% of the baseline), for example that a motor stop does
not change how many people leave. Nine did. Breakdown hours under little cash did not meet the test: +19 on 719 hours,
with an interval from -12 to +50, so too wide to rule out a change of more than 5%.

## Effects arrive in order

When the motor supplier stops on 1 September, compared week by week with the same year without the stop:

| Effect | First week in which the stop adds to it |
|---|---|
| Lines wait for parts | 2 |
| OEM orders are late | 4 |
| Penalties are booked | 8 |

Stock covers the first weeks, lateness follows the waiting, money follows the lateness.

## What this does and does not show

It shows that the parts of the company are connected and consistent. It does not show that the simulator predicts any
real company.

- The company and its figures are invented.
- Many of the expected signs follow directly from how the rules are written. A wrong sign would have shown a fault;
  a right one is not evidence about real companies.
- Some "unchanged" results hold by construction: each source of chance has its own random stream, so the number of
  leavers is exactly the same when only the supplier changes.
- The predictions for the motor stop, labour, cash, calm and no-causes cases were not blind: `baseline.md` already
  showed them for other seeds.
- The method of the order-of-effects check was changed after its first run. The first version looked for the first
  event that differed from the run without the stop, but two runs drift apart in small ways as soon as anything
  changes, so it reported noise. It was replaced by the weekly averages above.

A stricter attempt, asking whether known phenomena such as the bullwhip effect appear, did not pass:
`validation.md`.
