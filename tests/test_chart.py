import pytest
from pydantic import ValidationError

from opslab.chart import erpnext_tree
from opslab.profile import Enterprise, load

# What ERPNext requires of each company default account (Company.validate_default_accounts).
REQUIRED_TYPES = {
    "default_bank_account": "Bank",
    "default_cash_account": "Cash",
    "default_receivable_account": "Receivable",
    "default_payable_account": "Payable",
    "default_inventory_account": "Stock",
    "stock_adjustment_account": "Stock Adjustment",
    "stock_received_but_not_billed": "Stock Received But Not Billed",
    "asset_received_but_not_billed": "Asset Received But Not Billed",
    "capital_work_in_progress_account": "Capital Work in Progress",
    "accumulated_depreciation_account": "Accumulated Depreciation",
    "depreciation_expense_account": "Depreciation",
}


@pytest.fixture(scope="module")
def enterprise():
    return load()


def test_default_accounts_have_the_required_type(enterprise):
    types = {a.number: a.type for a in enterprise.accounts}
    for field, account_type in REQUIRED_TYPES.items():
        assert types[enterprise.account_defaults[field]] == account_type, field


def test_every_account_is_in_the_tree_under_its_own_root_type(enterprise):
    placed = {
        node["account_number"]: group["root_type"]
        for group in erpnext_tree(enterprise).values()
        for node in group.values()
        if isinstance(node, dict)
    }
    assert placed == {a.number: a.root for a in enterprise.accounts}


def test_type_under_the_wrong_root_is_rejected(enterprise):
    data = enterprise.model_dump()
    data["accounts"][0]["type"] = "Payable"
    with pytest.raises(ValidationError, match="not valid under"):
        Enterprise.model_validate(data)
