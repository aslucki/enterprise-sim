# Which station of the line is worth improving?

The gear motor line is simulated in 3D with a PLC program. A common shortcut is to calculate on paper: the slowest
station, including its average jam time, sets the rate. This study asks whether the simulation says something that
the calculation does not.

    uv run python -m opslab.validation.line stations      # about 100 minutes on four cores
    uv run python -m opslab.validation.line company "winder 10% faster=0.043"
    uv run python -m opslab.validation.line service

## The line

Each of the five stations in turn was made 10% faster, or given half as many jams. Each variant ran 8 hours on 10
seeds. Changes in output against the line as it is (95% interval):

| Change | Simulated | Calculated on paper |
|---|---|---|
| Coil winder 10% faster | +4.3% (+3.0 to +5.5) | +8.6% |
| Coil winder half the jams | +2.4% (+1.2 to +3.7) | +3.1% |
| Gear assembly half the jams | +2.5% (+1.5 to +3.6) | 0 |
| Rotor and stator press half the jams | +0.9% (+0.4 to +1.4) | 0 |
| Load tester half the jams | +0.8% (+0.3 to +1.4) | 0 |
| Any other station 10% faster | between -0.5% and +0.5% | 0 |

Both agree that the coil winder is the station to speed up. They differ in two ways:

- The calculation promises twice what the simulation finds for a faster winder. Once the winder is quicker, the other
  stations and their jams limit the line.
- The calculation says jams away from the slowest station cost nothing. In the simulation, halving the jams of gear
  assembly is worth as much as halving those of the winder. The likely reason is that the short buffers run empty or
  full while a jam is cleared.

With variation switched off (no jams, even work times) the faster winder gives +9.2%, close to the figure on paper,
and no other station matters. The difference comes from the variation.

## What it is worth to the company

The gain in line output was given to the company simulation as the speed of that line: one year, 30 seeds.
In the normal year:

| Change | Own-brand on time | OEM on time | Penalties | Profit after holding |
|---|---|---|---|---|
| Winder faster, simulated gain | +2.4 points | not clear | not clear | not clear |
| Winder faster, gain promised on paper | +3.5 points | +1.4 points | -EUR 19k | +EUR 44k |
| Gear assembly half the jams | +1.8 points | not clear | not clear | not clear |

With demand 20% higher (added after seeing that the normal year showed little):

| Change | Own-brand on time | OEM on time | Penalties | Profit after holding |
|---|---|---|---|---|
| Winder faster, simulated gain | +2.8 points | +5.2 points | -EUR 97k | +EUR 456k |
| Winder faster, gain promised on paper | +10.2 points | +6.8 points | -EUR 87k | +EUR 780k |
| Gear assembly half the jams | not clear | +2.9 points | not clear | +EUR 221k |

"Not clear" means the 95% interval includes no change. The same improvement is worth little in a normal year and much
when capacity is short, and the calculation on paper would have overstated its value by about 70%.

## How often to service the lines

| Service interval | Planned maintenance hours | Breakdown hours | Delivery and profit |
|---|---|---|---|
| 1.5 times as long | -294 | +170 | not clear |
| Twice as long | -444 | +359 | not clear |

Servicing less often saves more stopped hours than it adds in this company, and neither delivery nor profit moves
measurably. The link between service interval and breakdowns is assumed, so treat this as a question to take to real
maintenance records, not as advice.

## Limits

- The station times and jam figures are invented. The result is about this line; for a real one, the figures would
  have to be measured.
- A 10% faster station and half the jams are not equally costly, and no cost of either change is modelled.
- The simulated gain was measured on one product flow over 8 hours and applied to the line as a whole.
- The plan and three predictions about the line were written down before the runs, and all three held: both winder
  changes raise output; without variation no other station matters; with variation some other station does.
