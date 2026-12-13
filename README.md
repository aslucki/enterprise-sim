# Enterprise Operations Lab

Herschel Drive Systems as a simulated mid-sized manufacturer of electromechanical components, built to study how enterprise software,
production and the business environment interact, and what AI changes when added to it. The customers,
suppliers, products and figures are invented and describe no real business.

**Status:** the company and its processes are defined, and an empty ERPNext runs locally. No company data is
loaded into it and nothing is simulated yet.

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

## Layout

| Path | Content |
|---|---|
| [enterprise/](enterprise/) | Master data: organization, lines, products, parts, suppliers, customers, chart of accounts |
| [docs/company.md](docs/company.md) | The company and the operating tensions built into it |
| [docs/processes.md](docs/processes.md) | Core business processes, ownership and measures |
| [infra/erpnext/](infra/erpnext/) | Local ERPNext |
| [src/opslab/](src/opslab/) | Loading, validation and derived figures |
