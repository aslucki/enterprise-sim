# How good must automatic order entry be?

An example of a question the simulator can be asked: a program is to enter customers' orders instead of the sales
clerk. How accurate must it be to be worth it, and which of its mistakes cost money?

**No program or model reads anything here.** A "reader" is a set of figures: it enters every order at once, types a
share of them wrongly and misses a share. All rates and penalties are invented, so the amounts say how this simulated
company behaves, not what a real one would save.

## Answer, for this company

- A faultless reader pays about EUR 34k less in late penalties a year than the clerk (95% interval 24k to 44k), and
  earns about EUR 40k more (15k to 66k). That is the most that automating this step is worth here.
- With up to 2% of orders wrong, or up to 5% missed, a reader still pays clearly fewer penalties than the clerk.
- With 20% wrong or 10% missed it pays more than the clerk. In between, 60 runs cannot tell them apart.
- A wrong product is the costliest mistake. Wrong prices and duplicate orders cost next to nothing, partly because
  the simulator charges nothing for the work of sorting them out.

The break-even point depends on how often customers notice that a confirmation is wrong, a figure nobody has
measured. If they notice every time, even a reader with 20% wrong beats the clerk.

## Runs

Scenario `baseline`, 1 March to 30 November, seeds 401 to 460, the same random seeds for every arm. The criteria were
written down before the run. A first look on other seeds had shown that yearly profit varies too much to decide on,
so late penalties were chosen as the measure.

| Criterion | Result |
|---|---|
| A faultless reader pays fewer penalties than the clerk | pass, also with customers noticing 35% and 100% |
| A reader with 20% wrong pays more than a faultless one | pass |
| A reader with 20% wrong pays more than the clerk | pass at 70% (usual) and 35% noticed, **fail** at 100% |

| Arm | Late penalties, EUR k | OEM on time | Own on time | Penalties against the clerk, EUR k |
|---|--:|--:|--:|--:|
| Clerk today | 50 | 96% | 89% | - |
| Reader, none wrong | 16 | 99% | 96% | -34 |
| 1% wrong | 21 | 98% | 96% | -29 |
| 2% wrong | 25 | 98% | 96% | -26 |
| 5% wrong | 42 | 97% | 94% | -8 (not clear) |
| 10% wrong | 47 | 97% | 93% | -3 (not clear) |
| 20% wrong | 77 | 95% | 89% | +27 |
| 2% missed | 23 | 98% | 94% | -28 |
| 5% missed | 36 | 97% | 90% | -14 |
| 10% missed | 67 | 95% | 84% | +16 |

One kind of mistake at a time, on 5% of orders:

| Kind | Late penalties, EUR k | Against the clerk, EUR k |
|---|--:|--:|
| Product | 68 | +17 (not clear) |
| Date | 52 | +2 (not clear) |
| Quantity | 20 | -31 |
| Duplicate | 18 | -33 |
| Price | 16 | -34 |

Repeat with `uv run python -m opslab.validation.order_entry` (about 3 minutes on four cores).

## Limits

- The reader goes through the clerk's steps inside the simulator. A real program would work through ERPNext and mail
  (see [integration.md](integration.md)), which has not been compared over a long period.
- Customers send orders as PDFs in a fixed layout each, which a short script can read
  ([examples/order-entry](../examples/order-entry/orders.py)). Testing a language model would need messier mail:
  changes written in free text, corrections, references to earlier orders.
- [validation.md](validation.md) still holds: the simulator has not been shown fit for studying operations phenomena.
