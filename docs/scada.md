# SCADA

The operator's side of the [3D line](factory.md), in [FUXA](https://github.com/frangoteam/FUXA) (MIT): what each
station is doing, alarms, and buttons to stop it.

```bash
uv run opslab up                # starts it with everything else and loads the screen
uv run opslab line              # or: uv run opslab line L2 --live
```

Open http://localhost:1881. The screen fills once the line is running and publishing over OPC UA.

| On the screen | What it does |
|---|---|
| Lamp per station | waiting, working, blocked by the next station, fault or jammed |
| Units done, fed, good, rejected | the PLC's counters since Play |
| Stop / Release | sets or clears the station's `Fault` input; the stations behind it stop |
| Stop feeding / Feed | sets or clears `Halt` |
| Bell, top right | alarms |

A fault or a jam raises an alarm. It stays listed, also after the station has recovered, until someone acknowledges it.
A jam clears by itself; a stopped station waits for *Release*.

The screen is generated from [enterprise/](../enterprise/) by `src/opslab/scada.py`. `opslab up` loads it again each
time, so changes made in FUXA's editor are lost unless they are made in the code. Alarms are kept until
`opslab up --reset`.

## Limits

- No login. The page is served to this computer only.
- The container shares the computer's network, which needs Linux, because the line's OPC UA server listens only
  locally.
- A stop from the screen does not reach OpenMES as a reason, nor the yearly [simulation](simulation.md) as a breakdown.
