# Help for the buyer with supplier mail

Suppliers write their confirmations, new dates and part deliveries each in their own way. Today some of that mail
waits for days and some is forgotten. What does the company gain if its buyer is shown every change as it arrives?
The buyer stays and decides; the help only reads.

## Reading

A language model (Claude Haiku, run as a subagent that was given only the mail) read all 417 supplier mails of one
simulated year and returned the order number, the kind of message and the delivery date now meant. It got all of
them right, including 38 new dates and 17 part deliveries.

That is less than it sounds. The mails vary around 36 forms of supplier, kind and subject, they were written by a
Claude model, and each names one order. Real mail is messier. No simple script was tried for comparison.

## Effect on the company

60 runs, 1 March to 30 November, the same random seeds with and without help. Criteria were fixed before the model
read anything.

In the scenario where the motor supplier gets into trouble (`motor-crisis`):

| | Today | Change with help (95% interval) |
|---|--:|--:|
| Hours lines wait for parts | 382 | -84 (-125 to -43) |
| OEM orders on time | 92.7% | +1.1 points (+0.5 to +1.7) |
| Late penalties, EUR k | 115 | -28 (-48 to -7) |
| Express and second source, EUR k | 218 | +17 (+9 to +25) |
| Profit after holding cost, EUR k | 281 | +60 (+20 to +99) |

The buyer learns of delays in time to pay for another way, so that spending rises and the result still improves.

**In a normal year (`baseline`) the help changes nothing measurable.** Stock of parts covers the delays.

## What the gain depends on

- **Nothing may get lost.** If the help misses as many mails as are forgotten today (3%), the whole gain disappears,
  however fast it is. With 1% missed, waiting hours and OEM delivery are still better; penalties are no longer
  clearly lower. 55 changed dates read without error cannot show a miss rate below about 5% for those.
- **Half the improvement is not visible** in 60 runs.
- The buyer is assumed to act the same day on what is shown.
- Delay and forgetting rates, penalties and prices are invented. The amounts describe this simulated company.
- The cost of running the model is not counted.
- [validation.md](validation.md) still holds: the simulator has not been shown fit for studying operations phenomena.

## Repeat

```bash
uv run python -m opslab.validation.supplier_mail export data/mailtest   # then have a model write answers.jsonl there
uv run python -m opslab.validation.supplier_mail score data/mailtest
uv run python -m opslab.validation.supplier_mail effect 0.0
```
