"""Pay records: base pay and CTC (cost to company) per employee, in EUR.

Invented but consistent: base pay falls inside the level's band from the "Salary bands 2026"
document, and the same employee always gets the same numbers.
"""

import random
from dataclasses import dataclass

from mockhr.directory import Employee

# Level -> (band minimum, band maximum, bonus target as a share of base). L1-L6 match the
# salary bands document; EX is the executive band.
BANDS: dict[str, tuple[int, int, float]] = {
    "L1": (38_000, 52_000, 0.0),
    "L2": (55_000, 73_000, 0.05),
    "L3": (72_000, 94_000, 0.10),
    "L4": (89_000, 115_000, 0.10),
    "L5": (106_000, 136_000, 0.12),
    "L6": (123_000, 157_000, 0.15),
    "EX": (180_000, 260_000, 0.25),
}
BENEFITS = 6_000  # health insurance, pension match and allowances, per year
EFFECTIVE_DATE = "2026-04-01"


@dataclass(frozen=True)
class PayRecord:
    employee: str
    display_name: str
    level: str
    currency: str
    base_pay: int
    bonus_target: int
    benefits: int
    ctc: int
    effective_date: str


def level_for(title: str) -> str:
    t = title.lower()
    if t.startswith("chief") or t == "general counsel":
        return "EX"
    if t.startswith("vp"):
        return "L6"
    if any(w in t for w in ("manager", "lead", "staff", "controller")) and "office" not in t:
        return "L5"
    if "senior" in t:
        return "L4"
    if "intern" in t:
        return "L1"
    if any(w in t for w in ("associate", "paralegal", "office")):
        return "L2"
    return "L3"


def pay_for(employee: Employee) -> PayRecord | None:
    """The employee's pay record; None for contractors, who are paid by invoice, not payroll."""
    if "contractors" in employee.groups:
        return None
    level = level_for(employee.title)
    low, high, bonus_share = BANDS[level]
    rng = random.Random(f"pay:{employee.name}")  # noqa: S311 - invented data, not security
    base = round(rng.uniform(low, high), -2)
    bonus = round(base * bonus_share, -2)
    benefits = 0 if level == "L1" else BENEFITS
    return PayRecord(
        employee=employee.name,
        display_name=employee.display_name,
        level=level,
        currency="EUR",
        base_pay=int(base),
        bonus_target=int(bonus),
        benefits=benefits,
        ctc=int(base + bonus + benefits),
        effective_date=EFFECTIVE_DATE,
    )
