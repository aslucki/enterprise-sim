# Historian

Every change of the [3D line](factory.md)'s PLC variables is kept in TimescaleDB and shown in Grafana. The MES knows
states, counts and events; the historian keeps the signals themselves, so that a run can be studied afterwards.

```bash
infra/historian/setup.sh    # first time: writes infra/historian/.env and starts it
uv run opslab line          # or: uv run opslab line L2 --live
```

Open http://localhost:3000 and sign in as `admin` with `ADMIN_PASSWORD` from `infra/historian/.env`. The home
dashboard shows the state of each station over time and the units fed, good and rejected. It is reachable from this
machine only.

While either command runs, it records. Without a historian the line runs all the same and the command says that it is
not recording.

## What is stored

One table, `signals`: a row for each change of a variable.

| Column | Content |
|---|---|
| `time` | wall-clock time of the change, as the PLC's OPC UA server reports it |
| `sim_ms` | simulated time since Play, in milliseconds (`Main.Clock`) |
| `line` | the line, such as `L2` |
| `tag` | the PLC variable, such as `Main.State1` |
| `value` | a number; true is 1 |

```bash
docker compose -f infra/historian/compose.yaml exec db psql -U historian -d historian
```

Use `sim_ms` to measure durations: `time` runs as fast as the window was set to, so a minute of it can be four minutes
of the line's.

## Limits

- Only what happens while `opslab line` is running is recorded. Headless runs and the yearly
  [simulation](simulation.md) are not.
- Changes are sampled about every 0.1 s of real time, which is coarser in simulated time at higher speeds.
- The insides of the PLC's timers and station blocks are left out; the program's own variables are all there.
- Nothing is deleted or downsampled. `docker compose -f infra/historian/compose.yaml down -v` starts it empty.
