# Enterprise Operations Lab

Herschel Drive Systems as a simulated mid-sized manufacturer of electromechanical components, built to study how enterprise software,
production and the business environment interact, and what AI changes when added to it. The customers,
suppliers, products and figures are invented and describe no real business.

**Status:** the company and its processes are defined and its master data loads into a local ERPNext. The company runs in simulated time,
from customer orders to payments, with quality, maintenance, disruptions and scenario comparison.

An overview with a two-minute video, the checks and the first experiments:
[slucki.com/blog/simulated-factory](https://slucki.com/blog/simulated-factory/).

## Try it

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv run opslab summary   # validates the definition and prints revenue, margins and line utilization
uv run opslab simulate --no-erp --scenario motor-crisis   # one year of the company, in seconds
uv run opslab compare baseline motor-crisis               # two circumstances side by side
uv run pytest
```

These need no Docker and no ERPNext.

## Start everything

Requires Docker with Compose.

```bash
uv run opslab up            # start every system and bring the company up to today
uv run opslab up --reset    # delete all data and start again from 1 January 2026
```

The first run downloads the images, writes passwords to `.env` files under [infra/](infra/), loads the company into
ERPNext, simulates it up to now (about 20 minutes) and gives L2's open work orders to OpenMES. Run it again whenever
you come back: it starts what is stopped and books what has happened since. `--reset` asks before deleting, and takes
with it whatever you entered by hand in ERPNext or OpenMES.

| System | Address |
|---|---|
| ERPNext | http://localhost:8080 |
| [Mail](docs/mail.md) | IMAP on localhost:1143, SMTP on localhost:1025 |
| [OpenMES](docs/mes.md) | http://localhost:8081 |
| [Historian](docs/historian.md) (Grafana) | http://localhost:3000 |
| [SCADA](docs/scada.md) (FUXA) | http://localhost:1881 |

The [3D line](docs/factory.md) is not part of this: it needs Open Industry Project on the desktop. The sections below
are the same steps one at a time.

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

A simulation booked in ERPNext also needs the mail server:

```bash
cd infra/mail
cp .env.example .env          # set a password
docker compose up -d --build
```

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
uv run opslab simulate                                 # 1 January 2026 to today, booked in ERPNext (about 20 minutes)
uv run opslab simulate --no-erp --scenario motor-crisis  # the same without ERPNext, in seconds
uv run opslab compare calm baseline motor-crisis       # measures side by side
uv run opslab advance                                  # book what happened since the last run, up to today
uv run opslab snapshot save NAME                       # keep the company as it stands (docs/experiments.md)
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

## SCADA

An operator's screen for the 3D line with alarms, in FUXA: see [docs/scada.md](docs/scada.md).

## Layout

| Path | Content |
|---|---|
| [factory/](factory/) | 3D lines: scene, PLC program, tests |
| [enterprise/](enterprise/) | Master data: organization, lines, products, parts, suppliers, customers, chart of accounts |
| [docs/company.md](docs/company.md) | The company and the operating tensions built into it |
| [docs/processes.md](docs/processes.md) | Core business processes, ownership and measures |
| [docs/mail.md](docs/mail.md) | What suppliers write, and where to read it |
| [docs/integration.md](docs/integration.md) | Handing a process to a solution from outside |
| [docs/experiments.md](docs/experiments.md) | Starting from a chosen day, with ERPNext's clock set to it |
| [docs/simulation.md](docs/simulation.md) | How the simulation behaves, its event log and limits |
| [docs/adr/](docs/adr/) | Design decisions that bind later work |
| [docs/baseline.md](docs/baseline.md) | How the company does today, and what each decision would change |
| [docs/behaviour.md](docs/behaviour.md) | Checks that the simulated company behaves like a company |
| [docs/line-improvement.md](docs/line-improvement.md) | Experiment: which station of the line is worth improving |
| [docs/inspection.md](docs/inspection.md) | Experiment: finding defects in photographs of parts |
| [infra/erpnext/](infra/erpnext/) | Local ERPNext |
| [infra/mail/](infra/mail/) | Local mail server |
| [infra/vlm/](infra/vlm/) | Local vision-language model |
| [reference/](reference/) | External reference data |
| [scenarios/](scenarios/) | What goes wrong and which rules the company follows |
| [src/opslab/](src/opslab/) | Validation, simulation and ERPNext integration |

## Licence

[MIT](LICENSE): use, change and share it, including commercially. The licence does not cover the data and software
the experiments download or start, such as AutoVI, ERPNext or Open Industry Project, which have their own.
