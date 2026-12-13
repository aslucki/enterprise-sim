import csv
import io

from opslab.erp.load import COUNTRIES, chart_csv
from opslab.profile import load


def test_chart_csv_has_every_account_and_all_five_root_types():
    enterprise = load()
    rows = list(csv.DictReader(io.StringIO(chart_csv(enterprise).decode())))
    leaves = {r["Account Number"] for r in rows if r["Is Group"] == "0"}
    assert leaves == {a.number for a in enterprise.accounts}
    assert {r["Root Type"] for r in rows if not r["Parent Account"]} == {
        "Asset",
        "Liability",
        "Equity",
        "Income",
        "Expense",
    }


def test_every_party_country_is_known():
    enterprise = load()
    assert {p.country for p in [*enterprise.suppliers, *enterprise.customers]} <= COUNTRIES.keys()
