import argparse
from pathlib import Path

from opslab import economics
from opslab.profile import DEFAULT_PATH, load


def summary(path: Path) -> str:
    enterprise = load(path)
    units = economics.demand(enterprise)
    statement = economics.income_statement(enterprise)
    revenue = statement["revenue"]
    headcount = sum(d.headcount for d in enterprise.departments)

    out = [f"{enterprise.company.name}: {headcount} employees", "", "Annual plan (EUR million)"]
    out += [f"  {name.replace('_', ' '):18}{value / 1e6:7.2f}" for name, value in statement.items()]
    out += ["", "Revenue by segment"]
    out += [f"  {s:6}{v / revenue:6.0%}" for s, v in economics.revenue_by_segment(enterprise).items()]
    out += ["", "Product       units/year   revenue M   material share   line"]
    for p in enterprise.products:
        share = economics.material_cost(enterprise, p) / p.price
        out.append(f"  {p.id:10}{units[p.id]:>12,}{units[p.id] * p.price / 1e6:12.2f}{share:17.0%}   {p.line}")
    out += ["", "Line utilization at average demand"]
    utilization = economics.line_utilization(enterprise)
    out += [f"  {line.id}  {utilization[line.id]:4.0%}  {line.name}" for line in enterprise.lines]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(prog="opslab")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("summary", help="check the enterprise definition and print what it implies")
    command.add_argument("--path", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    print(summary(args.path))
