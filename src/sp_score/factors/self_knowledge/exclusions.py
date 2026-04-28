"""
Exclusion rules for the Self-Knowledge pillar.

Defines which SIC codes, complexity flags, and structural characteristics
are hard disqualifiers regardless of quality or misunderstanding scores.
"""
from __future__ import annotations

# SIC ranges → (start, end_inclusive, label)
_EXCLUDED_SIC: list[tuple[int, int, str]] = [
    (8000, 8099, "Healthcare"),
    (8100, 8199, "Healthcare"),
    (8200, 8299, "Healthcare"),
    (1300, 1399, "Energy"),
    (2910, 2999, "Energy"),
    (4910, 4991, "Energy"),
    (1000, 1499, "Mining/Energy"),
]

# (substring to match in lower-case company name or SIC description, label)
_KEYWORD_EXCLUSIONS: list[tuple[str, str]] = [
    ("ev charging", "EV charging"),
    ("electric vehicle charg", "EV charging"),
    ("quantum comput", "Quantum"),
    ("quantum technolog", "Quantum"),
    ("bitcoin mining", "Bitcoin mining"),
    ("cryptocurrency mining", "Bitcoin mining"),
    ("crypto mining", "Bitcoin mining"),
    ("digital asset mining", "Bitcoin mining"),
]

# SIC codes that are fintech-adjacent (used with SPAC/IPO age check)
_FINTECH_SICS = {6199, 6211, 6159, 6141, 6153, 6162}

# SaaS SIC codes (stock-comp-heavy check applies here)
_SAAS_SICS = set(range(7370, 7380))

# SBC/revenue threshold for stock-comp-heavy SaaS exclusion
SBC_REVENUE_THRESHOLD = 0.20


def check_sic_exclusions(sic: int) -> list[str]:
    reasons: list[str] = []
    for start, end, label in _EXCLUDED_SIC:
        if start <= sic <= end:
            reasons.append(label)
            break
    return reasons


def check_keyword_exclusions(company_name: str, sic_description: str = "") -> list[str]:
    text = (company_name + " " + sic_description).lower()
    return [label for kw, label in _KEYWORD_EXCLUSIONS if kw in text]


def check_revenue_history(revenue_years: int) -> list[str]:
    if revenue_years < 3:
        return [f"<3yr revenue history ({revenue_years}yr)"]
    return []


def check_sbc_heavy_saas(sic: int, sbc_ratio: float | None) -> list[str]:
    if sic in _SAAS_SICS and sbc_ratio is not None:
        if sbc_ratio > SBC_REVENUE_THRESHOLD:
            return [f"Stock-comp-heavy SaaS (SBC/rev={sbc_ratio:.0%})"]
    return []


def check_fintech_spac(sic: int, ipo_years_ago: float | None) -> list[str]:
    if sic in _FINTECH_SICS and ipo_years_ago is not None and ipo_years_ago < 2:
        return ["Fintech SPAC (<2yr public)"]
    return []


def get_all_exclusion_reasons(
    sic: int,
    company_name: str,
    revenue_years: int,
    sic_description: str = "",
    sbc_ratio: float | None = None,
    ipo_years_ago: float | None = None,
) -> list[str]:
    reasons: list[str] = []
    reasons += check_sic_exclusions(sic)
    reasons += check_keyword_exclusions(company_name, sic_description)
    reasons += check_revenue_history(revenue_years)
    reasons += check_sbc_heavy_saas(sic, sbc_ratio)
    reasons += check_fintech_spac(sic, ipo_years_ago)
    return reasons
