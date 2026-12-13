# Enterprise Operations Lab

Herschel Drive Systems as a simulated mid-sized manufacturer of electromechanical components, built to study how enterprise software,
production and the business environment interact, and what AI changes when added to it. The customers,
suppliers, products and figures are invented and describe no real business.

**Status:** the company and its processes are defined and its master data loads into a local ERPNext. A single order can be booked
from purchasing to payment; nothing is simulated yet.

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
materials and production lines. It can be run again after changing [enterprise/](enterprise/): records are updated,
not duplicated, and records removed from the files are left in place. To start over, `docker compose down -v`,
`up -d` and load again.

`uv run opslab walkthrough` then books one automotive order, from buying the parts to receiving payment, and
prints the resulting account balances. It needs an ERPNext without postings.

Exchange rates come from the National Bank of Poland and are stored in [reference/](reference/);
`uv run opslab fetch-rates` updates them.

## Layout

| Path | Content |
|---|---|
| [enterprise/](enterprise/) | Master data: organization, lines, products, parts, suppliers, customers, chart of accounts |
| [docs/company.md](docs/company.md) | The company and the operating tensions built into it |
| [docs/processes.md](docs/processes.md) | Core business processes, ownership and measures |
| [infra/erpnext/](infra/erpnext/) | Local ERPNext |
| [reference/](reference/) | External reference data |
| [src/opslab/](src/opslab/) | Loading, validation and derived figures |
