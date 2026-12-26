# Does the simulator show known phenomena?

**Not well enough to use it for experiments on them.** In the second round, two of six tests pass, one is
inconclusive and three fail. The bar set before the first run was: T1 and T2 pass, and at least five of the six.

The numbers are in [validation-results.md](validation-results.md), written by `uv run opslab validate`
(about 40 minutes on four cores).

## What was asked

Does a phenomenon known from the literature appear by itself, with the right direction, shape and size? Thresholds,
levels and the calculation each test is compared with were fixed before the runs. Two further checks, with a known
answer, test the code itself.

| Test | Question | First round | Second round |
|---|---|---|---|
| K1 | Does stock add up (stock = rate x time in stock)? | fail, then pass | pass |
| K2 | Does maintenance match its formula? | pass | pass |
| T1 | Does lateness rise steeply near full load, and more with long stoppages? | inconclusive | pass |
| T2 | Is a supply stop absorbed, then felt, and does it outlast itself? | fail | inconclusive |
| T3 | Does more finished stock hide defects for longer? | fail | fail |
| T4 | Does growth take cash, and a cash shortage come back as late deliveries? | fail | fail |
| T5 | Do wrong stock records stop lines that seem to have parts? | fail | pass |
| T6 | Can batches be both too small and too large? | fail | fail |

The first K1 failure was an error in the check, which ignored returned goods.

## What changed between the rounds

The second round is not independent of the first: the model and some criteria were changed after seeing why tests
failed. It used new random seeds.

In the model:

- Work order run times vary.
- Suppliers hold deliveries while a payment is overdue.
- Finished goods have limited room.
- Less finished stock is held. The level was chosen so that on-time delivery to car makers in the baseline is near
  95%.

In the criteria:

- T1: the control also switches run time variation off.
- T2: a shorter supply stop, so that the recovery fits in the period observed, and a new definition of recovered.
- T3: both main criteria rewritten; the required size of the second is now relative to how long causes live.
- T4: the calculation includes the extra taxes, and the cash shortage is deeper.
- T5: stoppages for parts counted shortly before now count too.

The T5 pass came after its criterion was widened, so it weighs less than a pass on the first definition.

## Reading the second round

- **T1 passes, but partly by very little.** With short stoppages lateness stays near zero up to 95% load, so the
  "steeper near full load" criterion is met by a few thousandths of a day. The difference that long stoppages make is
  clear.
- **T2** meets the first stop, the harmless short stop, the cheap-parts and the control criteria. The recovery time
  is too close to its limit to call, even with 60 seeds.
- **T3** shows more bad units with more stock, but the delay to the complaint and the size of the rise are outside
  the limits.
- **T4**: a cash shortage does cost deliveries. Growth takes less cash than the calculation says, and for a shorter
  time than required.
- **T5**: lost stock stops lines as expected, but customers never notice: all orders to car makers stay on time.
- **T6 measured nothing.** With the finished stock now held, hardly any order is late at any batch size. A check
  afterwards without finished stock showed a best batch in the middle on two of the three lines tested. This was on
  other seeds and after the fact, so it does not change the verdict.

One thing runs through T1, T5 and T6: finished stock absorbs the disturbance before it reaches the delivery date,
and the tests that measure lateness then see little or nothing.

The causes of the T3 and T4 failures have not been traced.

## What may be said

- The bookkeeping and the maintenance behaviour agree with their formulas.
- The simulator has **not** been shown fit for studying these operations phenomena.
- Even a full pass would not show that it predicts a real company. That needs a real company's data.
