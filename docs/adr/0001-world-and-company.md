# 1. The world is separate from the company

Status: accepted, 2026-12-24

## Context

Experiments change how the company works: a process is rebuilt, part of it perhaps automated. Comparing the result
with today's company means something only if everything the company cannot decide stays as it was. While both were
mixed in one module, changing a decision meant editing the simulator, and nothing showed where the line ran.

## Decision

The simulation has two parts.

| | World (`opslab.sim.world`) | Company (`opslab.sim.company`) |
|---|---|---|
| What it is | What the company cannot change by deciding | What the company decides and records |
| Examples | Demand, how customers choose and pay, suppliers' deliveries, breakdowns, causes of defects, absences, goods and machines | Planning, purchasing, quoting, dispatching, inspection, maintenance timing, shipping, payments, accounting |
| Changed by | Scenario parameters | Policy parameters, or different code |

The rules that keep them apart:

1. The world does not import the company, and the company does not import the world. They meet in
   [interface.py](../../src/opslab/sim/interface.py): what the world brings to the company, and what the company can do
   in the world. `opslab.sim.simulation` is the only module that puts the two together.
2. The company learns only what would reach a real company: messages and documents sent to it, what its people can see
   or count, its own records, and signals from its machines. Not causes, probabilities or future demand.
3. The company affects the world only through actions a real company could take.
4. Outside parties do not reason or converse. Customers, suppliers and carriers are parameters and draws from
   distributions; a message is only the form in which a drawn outcome arrives.
5. An experiment is a change to the company (a process, not a job title), possibly with world parameters that the
   change would move, and its cost. It does not edit world code.
6. The event log holds the truth and is for judging a run. A decision does not read it.
7. New code goes on one side. If it seems to need both, it is split, and the crossing is added to the interface.

## Consequences

- Scenario sections `demand`, `sales`, `staff`, `supply`, `production`, `quality`, `payments`, `penalties` and `finance`
  describe the world; `policy` describes the company.
- A change that only moves code gives the same events for the same seed.
- A test checks rule 1. The other rules need judgment in review.

## Where the code does not yet follow this

Kept so that the split changed no results. Each is to be fixed on its own, with the baseline rewritten.

- Production planning and dispatching see the true stock and work in progress, not the stock records.
- The sales forecast counts orders that are still unread in the mailbox.
- The simulated buyer acts on the facts a message was written from, not on its text.
- A supplier's luck is drawn order by order, so a company that orders differently meets different delays. The same
  holds for other draws made in the order the company acts (rule of thumb for comparisons: use several seeds).
- Only purchasing and the release and sequence of production can be run from outside the simulator's code
  ([integration](../integration.md)).
