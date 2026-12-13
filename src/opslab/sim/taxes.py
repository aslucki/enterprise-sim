"""Polish payroll deductions and income tax, as far as a company-level simulation needs them.

Averages per department stand in for individual payslips: the pension contribution cap for high earners,
employee capital plans (PPK) and personal reliefs are left out.
"""

EMPLOYEE_SOCIAL = 0.1371  # pension 9.76%, disability 1.5%, sickness 2.45%
EMPLOYER_SOCIAL = 0.2048  # pension, disability, accident insurance, Labour Fund and FGSP
HEALTH = 0.09  # of gross less the employee's social contributions
PIT_RATE, PIT_HIGHER_RATE = 0.12, 0.32
PIT_THRESHOLD = 10_000  # PLN a month: the yearly 120,000 spread evenly
PIT_RELIEF, PIT_COSTS = 300, 250  # PLN a month
CIT_RATE = 0.19


def payroll(total_cost: float, headcount: int, pln_per_eur: float) -> dict[str, float]:
    """Split a month's total employment cost (EUR) into what is earned, withheld and owed, also in EUR."""
    gross = total_cost / (1 + EMPLOYER_SOCIAL)
    person = gross / headcount * pln_per_eur
    social = person * EMPLOYEE_SOCIAL
    base = max(0.0, person - social - PIT_COSTS)
    tax = PIT_RATE * base + (PIT_HIGHER_RATE - PIT_RATE) * max(0.0, base - PIT_THRESHOLD) - PIT_RELIEF
    pit = max(0.0, tax) * headcount / pln_per_eur
    employee_zus = gross * (EMPLOYEE_SOCIAL + HEALTH * (1 - EMPLOYEE_SOCIAL))
    employer = total_cost - gross
    return {
        "gross": gross,
        "employer": employer,
        "pit": pit,
        "zus": employee_zus + employer,
        "net": gross - employee_zus - pit,
    }
