# Manufacturing execution

[OpenMES](https://github.com/Mes-Open/OpenMes) (AGPL-3.0) sits between ERPNext, which says what to make, and the
[3D line](factory.md), which makes it. It runs as its own system with its own database; this repository only talks to
its API.

```bash
infra/openmes/setup.sh      # first time: writes infra/openmes/.env and starts it on http://localhost:8081
uv run opslab mes-sync L2   # the line, its stations and products, and ERPNext's open work orders
```

Sign in as `admin` with the password in `infra/openmes/.env`.

| From ERPNext and `enterprise/` | In OpenMES |
|---|---|
| Line and its stations | Line and workstations |
| Product made on the line | Product type with a route through the stations |
| Shift pattern (8 hours from 06:00, every day) | Shifts |
| Submitted work order not yet finished | Work order for the quantity still to make |

Running the command again changes nothing; an order already in OpenMES is left as it is there.

## Making something

```bash
uv run opslab line L2 --live            # --every 2: minutes between reports
```

opens the [3D line](factory.md) and hands L2 over to it for as long as the window is open. It works on the order L2
was on. Press Play; every two minutes, and when you close the window, the new good and bad units are:

- added to the order in ERPNext: finished goods go into stock while the order stays *In Process*;
- recorded in OpenMES as a batch through the five stations;
- counted by the [simulation](simulation.md), which makes nothing on L2 meanwhile and carries on with the rest of the
  order afterwards.

The counts are read over OPC UA, so publishing must be switched on in the simulator.

**Station by station**, open *Shift Monitor* in OpenMES and pick a station. Each station's state and unit count arrive
as they change: working, waiting for a unit, finished but blocked, faulty or jammed. Jams and faults appear as stops
waiting for a reason. These signals do not move the order quantities; only the reports above do.

A demo, from a clean start: run `infra/openmes/setup.sh`, then the command above with `--every 1`, choose 4× speed,
and keep ERPNext's work order and OpenMES's order list open beside it. The first units arrive after about half a
minute of running.

## In the running company

When OpenMES is running, `opslab advance` repeats L2's production in it as the simulation books it in ERPNext: the
order when it starts, a batch through the five stations for what has been made (with scrap), and the order completed
when it is finished. OpenMES is told, it decides nothing, and ERPNext is still written only by the simulation.
Every event is stamped with its simulated moment: OpenMES's clock is set to it, see
[experiments](experiments.md). Only L2 is repeated; orders made before OpenMES took part are added when they report.
Without `--to` the events of the days since the last run are stamped with the time they were repeated.

## Limits

- What is recorded stays: there is no undo short of resetting ERPNext and simulating again.
- Single units are not tracked through the stations in OpenMES: it shows states and counts, and each report as a
  finished batch.
- Breakdowns are not simulated while the line is handed over; stop a station on the 3D line instead (`Fault1` to
  `Fault5`).
- OpenMES records events at the time they arrive, so it only follows the line from now on. The history since January
  stays as the simulation booked it.
- OpenMES is not a historian: it keeps states, events and counts. The [historian](historian.md) keeps every signal.
