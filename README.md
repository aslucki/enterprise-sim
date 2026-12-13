# Enterprise Operations Lab

Herschel Drive Systems as a simulated mid-sized manufacturer of electromechanical components, built to study how enterprise software,
production and the business environment interact, and what AI changes when added to it. The customers,
suppliers, products and figures are invented and describe no real business.

**Status:** the company and its processes are defined and its master data loads into a local ERPNext. The company runs in simulated time,
from customer orders to payments, with quality, maintenance, disruptions and scenario comparison.

## Try it

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv run opslab summary   # validates the definition and prints revenue, margins and line utilization
uv run pytest
```

## ERPNext

Requires Docker with Compose. The first start downloads the images and creates the site, which takes a few minutes.

```bash
cd infra/erpnext
cp .env.example .env          # set both passwords
docker compose up -d
```

Open http://localhost:8080 and log in as `Administrator` with `ADMIN_PASSWORD`. It is reachable from this
machine only and does not start again by itself after a reboot. `docker compose down` stops it and keeps the
data; adding `-v` deletes the data.

Then load the company (from the repository root):

```bash
uv run opslab load-erp
```

This creates the company, chart of accounts, VAT rules, exchange rates, suppliers, customers, items, bills of
materials, production lines and their stations. It can be run again after changing [enterprise/](enterprise/): records are updated,
not duplicated, and records removed from the files are left in place. To start over, `docker compose down -v`,
`up -d` and load again.

## Simulate

```bash
uv run opslab simulate                                 # 1 January 2026 to today, booked in ERPNext (about 10 minutes)
uv run opslab simulate --no-erp --scenario motor-crisis  # the same without ERPNext, in seconds
uv run opslab compare calm baseline motor-crisis       # measures side by side
uv run opslab advance                                  # book what happened since the last run, up to today
```

A run that books into ERPNext needs one without postings: `infra/erpnext/reset.sh` empties it (containers keep
running), then `uv run opslab load-erp`. How the company behaves and what is left out is described in
[docs/simulation.md](docs/simulation.md).

Exchange rates come from the National Bank of Poland and are stored in [reference/](reference/);
`uv run opslab fetch-rates` updates them.

## The line in 3D

Line L2 also runs as a physical simulation with its own PLC program and OPC UA: see [docs/factory.md](docs/factory.md).

## Manufacturing execution

ERPNext's open work orders for L2 go to OpenMES, a separate MES, and `uv run opslab line L2 --live` makes them on the
3D line, with quantities appearing in both as it runs: see [docs/mes.md](docs/mes.md).

## Historian

The 3D line's signals are kept in TimescaleDB and charted in Grafana: see [docs/historian.md](docs/historian.md).

## Layout

| Path | Content |
|---|---|
| [factory/](factory/) | 3D lines: scene, PLC program, tests |
| [enterprise/](enterprise/) | Master data: organization, lines, products, parts, suppliers, customers, chart of accounts |
| [docs/company.md](docs/company.md) | The company and the operating tensions built into it |
| [docs/processes.md](docs/processes.md) | Core business processes, ownership and measures |
| [docs/simulation.md](docs/simulation.md) | How the simulation behaves, its event log and limits |
| [infra/erpnext/](infra/erpnext/) | Local ERPNext |
| [reference/](reference/) | External reference data |
| [scenarios/](scenarios/) | What goes wrong and which rules the company follows |
| [src/opslab/](src/opslab/) | Validation, simulation and ERPNext integration |
