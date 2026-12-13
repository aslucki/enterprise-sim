# Enterprise Operations Lab

Herschel Drive Systems as a simulated mid-sized manufacturer of electromechanical components, built to study how enterprise software,
production and the business environment interact, and what AI changes when added to it. The customers,
suppliers, products and figures are invented and describe no real business.

**Status:** the company and its processes are defined. No enterprise software or simulation is running yet.

## Try it

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv run opslab summary   # validates the definition and prints revenue, margins and line utilization
uv run pytest
```

## Layout

| Path | Content |
|---|---|
| [enterprise/](enterprise/) | Master data: organization, lines, products, parts, suppliers, customers |
| [docs/company.md](docs/company.md) | The company and the operating tensions built into it |
| [docs/processes.md](docs/processes.md) | Core business processes, ownership and measures |
| [src/opslab/](src/opslab/) | Loading, validation and derived figures |
