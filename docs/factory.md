# The line in 3D

One line, L2 (gear motors), runs as a physical simulation in
[Open Industry Project](https://github.com/Open-Industry-Project/Open-Industry-Project) (MIT), controlled by a PLC
program in Structured Text. Units ride a belt through five stations. Each station holds its unit with a blade stop,
starts its machine, and releases the unit when the machine reports done and the next station is empty. The tester
reads each unit as good or bad, and bad ones are pushed into a bin.

The machines are the plant, the PLC only controls it. A machine takes a different time for every unit and now and then
jams for a while; how much is set for each station in [enterprise/](../enterprise/). The same seed gives the same
times and jams. Every station has its own stop because a unit is held still while it is worked on. The unit (a gear
motor on its carrier) and the machines are custom parts made for this line.

| Path | Content |
|---|---|
| [factory/l2/plc/program.st](../factory/l2/plc/program.st) | The control program, written by hand |
| [factory/l2/scene.json](../factory/l2/scene.json) | The layout and the machines' figures, written from [enterprise/](../enterprise/) by `uv run opslab build-line L2` |
| [factory/l2/parts/](../factory/l2/parts/) | The gear motor and the station machine, which does the timing |
| [factory/l2/tests/](../factory/l2/tests/) | What the line must do: pass units through, sort out bad ones, survive a faulty station |

## Running it

Open Industry Project is kept next to this repository (or wherever `OPSLAB_OIP` points); the line was built with its
commit `dd1000a`. Node 24 or newer is needed. Once, install its dependencies:

```bash
cd ../open-industry-project
npm ci && (cd apps/desktop && npm ci && npx install-electron)
```

**Live, with OPC UA**, one command from this repository:

```bash
uv run opslab line
```

It builds the simulator if needed, opens the line in the desktop app in dark mode and prints the PLC's signals in the
terminal until the window is closed. In the window: confirm that the project should be opened, switch on *Publish the
program's variables* under Simulation → Controller Properties (remembered for next time), and press Play. A browser
cannot show `opc.tcp://`; the terminal does. `uv run opslab watch` reads the same signals on its own. Write `Fault1`
to `Fault5` to stop a station, `Halt` to stop feeding.

The app gets a fresh copy of the line under `data/line/` each time, so edits made in the window stay there. Do not
open `factory/l2` in the app itself: it rewrites the files of a folder it has open and, at this commit, cannot open
the result again. Its log is `data/line/app.log`.

**Without graphics**, several hundred times faster than real time, from the simulator's folder:

```bash
npm run test-project -- ../enterprise_sim/factory/l2
npm run test-project -- ../enterprise_sim/factory/l2 --only flow.test.json --trace State1,Tested,Failed --json
```

`--trace` lists every change of the chosen signals in simulated time, which is how a run is measured.

What the PLC publishes during such a run is recorded by the [historian](historian.md), and [SCADA](scada.md) shows it on an
operator's screen.

## Measuring

```bash
uv run opslab measure L2 --hours 24
```

runs the line headless twice, with its variation and without, and prints units made, how much output the variation
costs, and for each station the share of time it was working, blocked by the next one, waiting for a unit and jammed.
It takes some minutes. With `--save` the result goes to `factory/l2/measurement.json`, which the
[yearly simulation](simulation.md) uses for L2's speed.

## What it does not show yet

- The times, spreads and jam rates are invented; only their effect on each other is simulated.
- Breakdowns and maintenance are not in the 3D line; they stay statistical in the [yearly simulation](simulation.md).
- Parts do not run out.
- 3% of units are bad, far more than on the real line, so that rejects appear in a short run.
