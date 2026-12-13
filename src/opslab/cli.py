import argparse
import sys
from datetime import date
from pathlib import Path

import httpx

from opslab import economics, rates
from opslab.erp import walkthrough
from opslab.erp.actions import Books
from opslab.erp.client import Client, ErpError
from opslab.erp.load import Loader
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
    commands.add_parser("load-erp", help="load the enterprise definition into the running ERPNext")
    commands.add_parser("walkthrough", help="book one order, from buying parts to payment, in ERPNext")
    command = commands.add_parser("fetch-rates", help="update the stored NBP exchange rates")
    command.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    command.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    if args.command == "summary":
        print(summary(args.path))
    elif args.command == "fetch-rates":
        print(f"{rates.fetch(args.start, args.end)} rates written to {rates.PATH}")
    else:
        try:
            if args.command == "load-erp":
                Loader(Client(), load()).run()
            else:
                books = Books(Client(), load())
                walkthrough.run(books)
                print("\nBalances, PLN (debit positive)")
                names = {a.number: a.name for a in books.enterprise.accounts}
                for number, balance in books.balances().items():
                    print(f"  {number}  {names[number]:45}{balance:14,.2f}")
        except (ErpError, RuntimeError, httpx.TransportError) as error:
            sys.exit(f"error: {error}")
