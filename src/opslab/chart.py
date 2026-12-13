"""Turn the flat chart of accounts into the nested form ERPNext's create_charts accepts."""

from opslab.profile import Enterprise

GROUPS = {
    "0": "Fixed assets",
    "1": "Cash and bank loans",
    "2": "Settlements and claims",
    "3": "Materials and goods",
    "4": "Costs by nature",
    "6": "Products and accruals",
    "7": "Revenue and related costs",
    "8": "Equity, provisions and result",
}

SIDES = {
    "Asset": ("A", "assets"),
    "Liability": ("L", "liabilities"),
    "Equity": ("E", "equity"),
    "Income": ("I", "income"),
    "Expense": ("X", "expenses"),
}


def erpnext_tree(enterprise: Enterprise) -> dict:
    """One top group per numbering group and root type: ERPNext gives a subtree its top group's root type."""
    sides: dict[str, set[str]] = {}
    for account in enterprise.accounts:
        sides.setdefault(account.number[0], set()).add(account.root)

    tree = {}
    for account in sorted(enterprise.accounts, key=lambda a: a.number):
        digit = account.number[0]
        group_name, group_number = GROUPS[digit], digit
        if len(sides[digit]) > 1:
            suffix, side = SIDES[account.root]
            group_name, group_number = f"{group_name} ({side})", f"{digit}{suffix}"
        group = tree.setdefault(group_name, {"account_number": group_number, "root_type": account.root, "is_group": 1})

        node = {"account_number": account.number}
        if account.type:
            node["account_type"] = account.type
        node["account_currency"] = account.currency or "PLN"
        group[account.name] = node
    return tree
