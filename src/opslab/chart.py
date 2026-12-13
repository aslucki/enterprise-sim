"""Turn the flat chart of accounts into the nested form ERPNext's create_charts accepts."""

from opslab.profile import Enterprise

TEAMS = {
    "0": "Aktywa trwałe",
    "1": "Środki pieniężne i kredyty bankowe",
    "2": "Rozrachunki i roszczenia",
    "3": "Materiały i towary",
    "4": "Koszty według rodzajów",
    "6": "Produkty i rozliczenia międzyokresowe",
    "7": "Przychody i koszty związane z ich osiągnięciem",
    "8": "Kapitały, rezerwy i wynik finansowy",
}

SIDES = {
    "Asset": ("A", "aktywa"),
    "Liability": ("P", "zobowiązania"),
    "Equity": ("E", "kapitał"),
    "Income": ("R", "przychody"),
    "Expense": ("K", "koszty"),
}


def erpnext_tree(enterprise: Enterprise) -> dict:
    """One top group per zespół and root type: ERPNext gives a whole subtree the root type of its top group."""
    sides_in_team: dict[str, set[str]] = {}
    for account in enterprise.accounts:
        sides_in_team.setdefault(account.number[0], set()).add(account.root)

    tree = {}
    for account in sorted(enterprise.accounts, key=lambda a: a.number):
        team = account.number[0]
        group_name, group_number = TEAMS[team], team
        if len(sides_in_team[team]) > 1:
            suffix, side = SIDES[account.root]
            group_name, group_number = f"{group_name} ({side})", f"{team}{suffix}"
        group = tree.setdefault(group_name, {"account_number": group_number, "root_type": account.root, "is_group": 1})

        node = {"account_number": account.number}
        if account.type:
            node["account_type"] = account.type
        node["account_currency"] = account.currency or "PLN"
        group[account.name] = node
    return tree
