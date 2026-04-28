"""
Self-Knowledge factor computation.

Produces a 0-1 score and exclusion flags for a given ticker. Exclusions (e.g., wrong
sector, too young, too complex) hard-gate the name to REJECT regardless of other pillars.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime

from sp_score.data.edgar.xbrl import _extract_annual
from sp_score.factors.quality.grading import (
    grade_from_percentile,
    peer_z,
    percentile_rank,
    winsorise,
)
from sp_score.factors.self_knowledge.exclusions import get_all_exclusion_reasons

# Stoic Point's known portfolio longs for correlation guard
KNOWN_LONGS: list[str] = [
    "HGV", "PFGC", "CMCSA", "GDDY", "PRGO", "FEYE",
    "MSGS", "CHDN", "CNXN", "FWRD", "DOOR", "UFPI",
    "EPRT", "ALTG", "REZI",
]

# SBC XBRL tag
_SBC_TAGS = ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"]


@dataclass
class SelfKnowledgeInput:
    ticker: str
    sic: int
    company_name: str
    revenue_years: int
    sic_description: str = ""
    sbc_ratio: float | None = None
    ipo_years_ago: float | None = None
    num_segments: int = 1
    change_events_180d: list[str] = field(default_factory=list)
    activist_13d: bool = False
    insider_cluster_buy: bool = False
    portfolio_correlation_max: float | None = None


@dataclass
class SelfKnowledgeResult:
    ticker: str
    excluded: bool
    exclusion_reasons: list[str]
    grade: str
    score_0_to_1: float
    business_complexity: float
    archetype_tags: list[str]
    portfolio_correlation_max: float | None


def _business_complexity(num_segments: int, sic: int) -> float:
    """
    0-1 complexity score. Higher = harder for the fund to develop an edge.
    Base driven by SIC (sector legibility), plus a segment penalty.
    """
    # Conglomerates / blank-check holding companies
    if sic in (6719, 6726):
        return 1.0

    # Base complexity by SIC range
    if 6020 <= sic <= 6499:     # Banks, credit, brokers, insurance
        base = 0.75
    elif 6500 <= sic <= 6799:   # Real estate, investment holding
        base = 0.60
    elif 8000 <= sic <= 8299:   # Health / professional services (usually excluded)
        base = 0.70
    elif 7370 <= sic <= 7379:   # Software / data processing
        base = 0.25
    elif 4800 <= sic <= 4899:   # Telecom / cable
        base = 0.40
    elif 4900 <= sic <= 4999:   # Utilities
        base = 0.45
    elif 4000 <= sic <= 4799:   # Transportation
        base = 0.30
    elif 5000 <= sic <= 5999:   # Wholesale and retail trade
        base = 0.15
    elif 7000 <= sic <= 7369:   # Hospitality, personal, business services
        base = 0.30
    elif 7380 <= sic <= 7999:   # Other services
        base = 0.35
    elif 2800 <= sic <= 2999:   # Chemicals / pharma sub-sector of manufacturing
        base = 0.35
    elif 2000 <= sic <= 3999:   # Manufacturing (broad)
        base = 0.25
    elif 1000 <= sic <= 1999:   # Mining, construction
        base = 0.35
    else:
        base = 0.30

    # Segment penalty: each segment above 1 adds 0.10, cap at 0.40
    seg_penalty = min((num_segments - 1) * 0.10, 0.40)
    return round(min(base + seg_penalty, 1.0), 3)


def _archetype_tags(inp: SelfKnowledgeInput) -> list[str]:
    tags: list[str] = []
    if "CompletionOfAcquisitionOrDisposition" in inp.change_events_180d:
        tags.append("spinoff_or_divestiture")
    if "DepartureOfDirectorsOrOfficers" in inp.change_events_180d:
        tags.append("new_ceo")
    if inp.activist_13d:
        tags.append("post_activist")
    if inp.insider_cluster_buy:
        tags.append("insider_cluster_buy")
    if "NonRelianceOnPriorFinancials" in inp.change_events_180d:
        tags.append("restatement")
    return tags


def compute_self_knowledge(inp: SelfKnowledgeInput) -> SelfKnowledgeResult:
    exclusion_reasons = get_all_exclusion_reasons(
        sic=inp.sic,
        company_name=inp.company_name,
        revenue_years=inp.revenue_years,
        sic_description=inp.sic_description,
        sbc_ratio=inp.sbc_ratio,
        ipo_years_ago=inp.ipo_years_ago,
    )
    excluded = len(exclusion_reasons) > 0

    complexity = _business_complexity(inp.num_segments, inp.sic)
    tags = _archetype_tags(inp)

    # Grade: excluded → D; else based on complexity (lower complexity = better SK)
    if excluded:
        grade, score = "D", 0.0
    else:
        # High-archetype-tag names get a bonus (we have informational edge)
        archetype_bonus = min(len(tags) * 0.1, 0.3)
        raw_score = max(0.0, (1.0 - complexity) + archetype_bonus)
        score = min(raw_score, 1.0)
        grade = grade_from_percentile(score)

    return SelfKnowledgeResult(
        ticker=inp.ticker,
        excluded=excluded,
        exclusion_reasons=exclusion_reasons,
        grade=grade,
        score_0_to_1=score,
        business_complexity=complexity,
        archetype_tags=tags,
        portfolio_correlation_max=inp.portfolio_correlation_max,
    )


def sbc_ratio_from_facts(facts: dict, latest_fy: int) -> float | None:
    """Extract SBC/Revenue for the latest fiscal year.

    facts should be the inner facts dict (containing a 'us-gaap' key),
    i.e. the value of company_facts()['facts'].
    """
    inner = facts if "us-gaap" in facts else facts.get("facts", {})
    sbc_data = _extract_annual(inner, _SBC_TAGS)  # type: ignore[arg-type]
    rev_data = _extract_annual(
        inner,
        ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    )
    sbc = sbc_data.get(latest_fy)
    rev = rev_data.get(latest_fy)
    if sbc and rev and rev > 0:
        return sbc / rev
    return None


def ipo_years_ago_from_submissions(sub: dict) -> float | None:
    """Estimate years since IPO from EDGAR filing history."""
    filings = sub.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    dates = filings.get("filingDate", [])
    for form, d in zip(forms, dates):
        if form in ("S-1", "S-11", "F-1"):
            try:
                ipo_date = datetime.strptime(d, "%Y-%m-%d").date()
                return (date.today() - ipo_date).days / 365.25
            except Exception:
                pass
    return None
