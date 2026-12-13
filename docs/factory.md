# The line in 3D

One line, L2 (gear motors), runs as a physical simulation in
[Open Industry Project](https://github.com/Open-Industry-Project/Open-Industry-Project) (MIT), controlled by a PLC
program in Structured Text. Units ride a belt through five stations; each holds its unit with a blade stop for its
process time and releases it when the next station is empty. The tester reads each unit as good or bad, and bad ones
are pushed into a bin.

| Path | Content |
|---|---|
| [factory/l2/plc/program.st](../factory/l2/plc/program.st) | The control program, written by hand |
| [factory/l2/scene.json](../factory/l2/scene.json), [config.st](../factory/l2/plc/config.st) | The layout and station times, written from [enterprise/](../enterprise/) by `uv run opslab build-line L2` |
| [factory/l2/tests/](../factory/l2/tests/) | What the line must do: pass units through, sort out bad ones, survive a faulty station |

## Running it

Open Industry Project is kept next to this repository; the line was built with its commit `dd1000a`. Its README says
how to start it. Node 24 or newer is needed.

**Without graphics**, several hundred times faster than real time, from its folder:

```bash
npm run test-project -- ../enterprise_sim/factory/l2
npm run test-project -- ../enterprise_sim/factory/l2 --only flow.test.json --trace State1,Tested,Failed --json
```

`--trace` lists every change of the chosen signals in simulated time, which is how a run is measured.

**Live, with OPC UA**, in the desktop app (`npm run dev` in its root, then `npm start` in `apps/desktop`): open the
folder `factory/l2`, switch on *Publish the program's variables* under Simulation → Controller Properties, and press
Play. A browser cannot show `opc.tcp://`; this does, from this repository:

```bash
uv run opslab watch
```

Write `Fault1` to `Fault5` to stop a station, `Halt` to stop feeding.

## What it does not show yet

- Every unit takes exactly the same time, and nothing jams: there is no variation to measure until it is added.
- Breakdowns and maintenance are not in the 3D line; they stay statistical in the [yearly simulation](simulation.md).
- Parts do not run out, and results do not yet flow into the yearly simulation.
- 3% of units are bad, far more than on the real line, so that rejects appear in a short run.
