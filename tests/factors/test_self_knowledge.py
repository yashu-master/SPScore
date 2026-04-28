from __future__ import annotations

import pytest

from sp_score.factors.self_knowledge.exclusions import (
    SBC_REVENUE_THRESHOLD,
    check_fintech_spac,
    check_keyword_exclusions,
    check_revenue_history,
    check_sbc_heavy_saas,
    check_sic_exclusions,
    get_all_exclusion_reasons,
)
from sp_score.factors.self_knowledge.factors import (
    SelfKnowledgeInput,
    _archetype_tags,
    _business_complexity,
    compute_self_knowledge,
    ipo_years_ago_from_submissions,
    sbc_ratio_from_facts,
)


# ---------------------------------------------------------------------------
# SIC exclusions
# ---------------------------------------------------------------------------

def test_healthcare_sic_excluded():
    assert check_sic_exclusions(8011) == ["Healthcare"]


def test_energy_sic_excluded():
    assert check_sic_exclusions(1311) == ["Energy"]


def test_clean_sic_not_excluded():
    assert check_sic_exclusions(5900) == []


def test_sic_boundary_not_excluded():
    # 8000 is excluded, 7999 is not
    assert check_sic_exclusions(7999) == []
    assert check_sic_exclusions(8000) == ["Healthcare"]


# ---------------------------------------------------------------------------
# Keyword exclusions
# ---------------------------------------------------------------------------

def test_ev_charging_excluded():
    reasons = check_keyword_exclusions("ABC EV Charging Corp", "")
    assert "EV charging" in reasons


def test_bitcoin_mining_excluded():
    reasons = check_keyword_exclusions("Digital Asset Mining Inc", "")
    assert "Bitcoin mining" in reasons


def test_quantum_excluded():
    reasons = check_keyword_exclusions("Quantum Technologies LLC", "")
    assert "Quantum" in reasons


def test_clean_name_not_excluded():
    assert check_keyword_exclusions("Hilton Grand Vacations", "") == []


# ---------------------------------------------------------------------------
# Revenue history
# ---------------------------------------------------------------------------

def test_insufficient_revenue_history():
    assert check_revenue_history(2) != []


def test_sufficient_revenue_history():
    assert check_revenue_history(3) == []
    assert check_revenue_history(10) == []


# ---------------------------------------------------------------------------
# SBC-heavy SaaS
# ---------------------------------------------------------------------------

def test_saas_heavy_sbc_excluded():
    reasons = check_sbc_heavy_saas(sic=7372, sbc_ratio=0.25)
    assert len(reasons) == 1
    assert "SaaS" in reasons[0]


def test_saas_light_sbc_not_excluded():
    assert check_sbc_heavy_saas(sic=7372, sbc_ratio=0.10) == []


def test_non_saas_heavy_sbc_not_excluded():
    # SIC 5999 is not SaaS — threshold doesn't apply
    assert check_sbc_heavy_saas(sic=5999, sbc_ratio=0.50) == []


def test_saas_no_sbc_data_not_excluded():
    assert check_sbc_heavy_saas(sic=7372, sbc_ratio=None) == []


# ---------------------------------------------------------------------------
# Fintech SPAC
# ---------------------------------------------------------------------------

def test_fintech_spac_excluded():
    reasons = check_fintech_spac(sic=6199, ipo_years_ago=1.0)
    assert "Fintech SPAC" in reasons[0]


def test_fintech_old_enough_not_excluded():
    assert check_fintech_spac(sic=6199, ipo_years_ago=3.0) == []


def test_non_fintech_sic_not_excluded():
    assert check_fintech_spac(sic=5900, ipo_years_ago=0.5) == []


# ---------------------------------------------------------------------------
# Business complexity
# ---------------------------------------------------------------------------

def test_conglomerate_max_complexity():
    assert _business_complexity(1, 6719) == 1.0


def test_single_segment_zero_complexity():
    assert _business_complexity(1, 5900) == 0.0


def test_five_segment_max_complexity():
    assert _business_complexity(5, 5900) == 1.0


def test_three_segment_partial_complexity():
    assert _business_complexity(3, 5900) == pytest.approx(0.5, abs=0.01)


# ---------------------------------------------------------------------------
# Archetype tags
# ---------------------------------------------------------------------------

def _make_input(**kwargs) -> SelfKnowledgeInput:
    defaults = dict(
        ticker="TEST", sic=5900, company_name="Test Co", revenue_years=5
    )
    return SelfKnowledgeInput(**{**defaults, **kwargs})


def test_no_events_no_tags():
    inp = _make_input()
    assert _archetype_tags(inp) == []


def test_spinoff_tag():
    inp = _make_input(change_events_180d=["CompletionOfAcquisitionOrDisposition"])
    assert "spinoff_or_divestiture" in _archetype_tags(inp)


def test_new_ceo_tag():
    inp = _make_input(change_events_180d=["DepartureOfDirectorsOrOfficers"])
    assert "new_ceo" in _archetype_tags(inp)


def test_restatement_tag():
    inp = _make_input(change_events_180d=["NonRelianceOnPriorFinancials"])
    assert "restatement" in _archetype_tags(inp)


def test_activist_tag():
    inp = _make_input(activist_13d=True)
    assert "post_activist" in _archetype_tags(inp)


def test_insider_cluster_tag():
    inp = _make_input(insider_cluster_buy=True)
    assert "insider_cluster_buy" in _archetype_tags(inp)


# ---------------------------------------------------------------------------
# compute_self_knowledge
# ---------------------------------------------------------------------------

def test_excluded_ticker_gets_grade_d():
    inp = _make_input(sic=8011)  # Healthcare
    result = compute_self_knowledge(inp)
    assert result.excluded is True
    assert result.grade == "D"
    assert result.score_0_to_1 == 0.0
    assert len(result.exclusion_reasons) > 0


def test_clean_simple_company_gets_high_score():
    inp = _make_input(sic=5900, num_segments=1)
    result = compute_self_knowledge(inp)
    assert result.excluded is False
    assert result.score_0_to_1 == pytest.approx(1.0, abs=0.01)


def test_archetype_bonus_raises_score():
    without = _make_input(sic=5900, num_segments=2)
    with_tags = _make_input(
        sic=5900, num_segments=2,
        activist_13d=True, insider_cluster_buy=True
    )
    r_without = compute_self_knowledge(without)
    r_with = compute_self_knowledge(with_tags)
    assert r_with.score_0_to_1 > r_without.score_0_to_1


def test_result_has_ticker():
    inp = _make_input(ticker="HGV")
    result = compute_self_knowledge(inp)
    assert result.ticker == "HGV"


# ---------------------------------------------------------------------------
# Helpers: sbc_ratio_from_facts, ipo_years_ago_from_submissions
# ---------------------------------------------------------------------------

def test_sbc_ratio_from_facts_valid():
    us_gaap = {
        "ShareBasedCompensation": {
            "units": {"USD": [
                {"form": "10-K", "fp": "FY", "fy": 2023, "val": 10_000_000, "accn": "x", "filed": "2024-01-01", "end": "2023-12-31", "frame": ""}
            ]}
        },
        "Revenues": {
            "units": {"USD": [
                {"form": "10-K", "fp": "FY", "fy": 2023, "val": 100_000_000, "accn": "x", "filed": "2024-01-01", "end": "2023-12-31", "frame": ""}
            ]}
        },
    }
    # Pass with us-gaap key directly (inner facts dict)
    ratio = sbc_ratio_from_facts({"us-gaap": us_gaap}, 2023)
    assert ratio == pytest.approx(0.10, abs=0.001)


def test_sbc_ratio_from_facts_missing_returns_none():
    assert sbc_ratio_from_facts({}, 2023) is None


def test_ipo_years_ago_from_s1():
    sub = {
        "filings": {
            "recent": {
                "form": ["S-1", "10-K"],
                "filingDate": ["2020-01-15", "2024-01-15"],
            }
        }
    }
    years = ipo_years_ago_from_submissions(sub)
    assert years is not None
    assert 4.0 < years < 7.0  # ~5-6 years from 2020 to 2025-2026


def test_ipo_years_ago_no_s1_returns_none():
    sub = {"filings": {"recent": {"form": ["10-K"], "filingDate": ["2024-01-15"]}}}
    assert ipo_years_ago_from_submissions(sub) is None
