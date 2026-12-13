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
| Submitted work order not yet finished | Work order for the quantity still to make |

Running the command again changes nothing; an order already in OpenMES is left as it is there.

## Not yet connected

- Production on the 3D line does not count towards the orders, and nothing goes back to ERPNext.
- OpenMES records its own events at the time they arrive, so it can only follow the line from now on. The history
  since January stays as the [simulation](simulation.md) booked it.
- OpenMES is not a historian: it keeps states, events and counts, not every signal.
