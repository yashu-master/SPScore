"""
SP Score rubric — 5 components, 0-100 total.

  CE  = 30  Change Event        (is there a concrete mispricing-generating event?)
  Q   = 25  Quality             (business we'd want to own without the event?)
  M   = 25  Misunderstanding    (articulable gap between consensus and reality?)
  SK  = 10  Self-Knowledge      (can we underwrite our own blind spots?)
  SPF = 10  Stoic Point Fit     (does this look like names they actually buy?)

Action bands:
  85-100  BUY_CANDIDATE   Canonical Stoic Point fit — deep-dive package
  70-84   DEEP_DIVE       Strong fit — 8-hour diligence sprint
  55-69   WATCH           Worth a two-hour look
  40-54   MONITOR         Track the change-event clock; revisit at catalyst
  <40     REJECT          Pass

Quality gate: quality_pts < 8/25 forces REJECT regardless of total score.
SK gate: sk_excluded (sector/SBC/revenue) forces REJECT.

LLM-derived sub-metrics score 0 in this quant-only pass.
LLM enrichment may overwrite ce_llm_pts / q_llm_pts / m_llm_pts / sk_llm_pts.
"""
from __future__ import annotations

import json
import math


# ---------------------------------------------------------------------------
# Action bands
# ---------------------------------------------------------------------------

_QUALITY_GATE_PTS = 8    # must score ≥8/25 on Quality to avoid hard REJECT
_RED_FLAG_HARD_STOP = 5  # red_flag_penalty ≥ 5 forces REJECT (governance/fraud/structure)


def sp_final_action(
    sp_score: float, quality_pts: float, sk_excluded: bool, red_flag_penalty: float = 0.0
) -> str:
    if sk_excluded or quality_pts < _QUALITY_GATE_PTS or red_flag_penalty >= _RED_FLAG_HARD_STOP:
        return "REJECT"
    if sp_score >= 85:
        return "BUY_CANDIDATE"
    if sp_score >= 70:
        return "DEEP_DIVE"
    if sp_score >= 55:
        return "WATCH"
    if sp_score >= 40:
        return "MONITOR"
    return "REJECT"


# ---------------------------------------------------------------------------
# Change Event  (0-30)
# ---------------------------------------------------------------------------
# Sub-metric maxima: event_type=6, recency=5, forced_seller=3,
#   insider_align=3, severity=4 → quant max=21; LLM adds hidden_value=3,
#   catalyst_clock=3, mckinsey=3 → full max=30.

_TAG_EVENT_PTS: dict[str, int] = {
    "spinoff_or_divestiture": 6,
    "new_ceo": 5,
    "post_activist": 4,
    "restatement": 2,
}


def score_change_event(row: dict) -> dict:
    tags: list[str] = json.loads(row.get("sk_archetype_tags") or "[]")
    events: list[str] = json.loads(row.get("change_events_180d") or "[]")
    activist = bool(row.get("activist_13d"))
    insider = bool(row.get("insider_cluster_buy"))

    # 1. Event type (max 6)
    event_type_pts = 0
    for tag, pts in _TAG_EVENT_PTS.items():
        if tag in tags:
            event_type_pts = max(event_type_pts, pts)
    if event_type_pts == 0 and events:
        event_type_pts = 3  # unclassified event still detected

    # 2. Recency (max 5): all events are in 180d window = ≤6mo → 4pts
    #    The 6-18mo peak (5pts) requires stored filing dates; 4 is a safe proxy.
    recency_pts = 4 if (events or activist or insider) else 0

    # 3. Greenblatt: forced-seller dynamic (max 3)
    forced_seller_pts = 3 if activist else 0

    # 4. Greenblatt: insider alignment post-event (max 3)
    insider_align_pts = 3 if insider else 0

    # 5. Severity of forced selling (max 4)
    if "restatement" in tags:
        severity_pts = 4       # delinquent-filer / accounting restatement
    elif activist:
        severity_pts = 3       # sponsor / activist overhang
    elif events:
        severity_pts = 2       # index / parent-driven selling inferred
    else:
        severity_pts = 0

    # LLM sub-metrics: hidden_value_sotp=3, catalyst_clock=3, mckinsey_restructuring=3
    llm_pts = int(row.get("ce_llm_pts") or 0)

    total = (event_type_pts + recency_pts + forced_seller_pts
             + insider_align_pts + severity_pts + llm_pts)
    return {"ce_score": float(min(total, 30))}


# ---------------------------------------------------------------------------
# Quality  (0-25)
# ---------------------------------------------------------------------------
# Sub-metric maxima: roic=5, gross_margin=3, fcf=3, leverage=3,
#   owner_operator=3, revenue_vintage=2 → quant max=19;
#   LLM adds moat=4, capital_alloc=2 → full max=25 (capped if quant+llm > 25).

def score_quality(row: dict) -> dict:
    roic = row.get("roic")
    fcf_margin = row.get("fcf_margin")
    gross_margin = row.get("gross_margin")
    interest_coverage = row.get("interest_coverage")
    revenue_years = int(row.get("revenue_years") or 3)
    insider = bool(row.get("insider_cluster_buy"))

    def _valid(v) -> bool:
        return v is not None and not (isinstance(v, float) and math.isnan(v))

    # 1. ROIC (max 5)
    roic_pts = 0
    if _valid(roic):
        if roic >= 0.15:
            roic_pts = 5
        elif roic >= 0.10:
            roic_pts = 3

    # 2. Gross margin stable/expanding (max 3)
    #    Rubric: software longs cluster 65-75%+; services/industrials need moat substitute.
    #    Proxy: GM level as a quality signal.
    gm_pts = 0
    if _valid(gross_margin):
        if gross_margin >= 0.60:
            gm_pts = 3
        elif gross_margin >= 0.40:
            gm_pts = 2
        elif gross_margin >= 0.20:
            gm_pts = 1

    # 3. FCF quality: FCF/Net Income ≥ 80% (max 3)
    #    Proxy: positive FCF margin (cfo - capex / revenue)
    fcf_pts = 0
    if _valid(fcf_margin):
        if fcf_margin >= 0.15:
            fcf_pts = 3
        elif fcf_margin >= 0.05:
            fcf_pts = 2
        elif fcf_margin >= 0.0:
            fcf_pts = 1

    # 4. Net Debt / EBITDA < 3x (max 3)
    #    Proxy: interest coverage (IC >10 ≈ ND/EBITDA <1x)
    lev_pts = 0
    if _valid(interest_coverage):
        if interest_coverage > 10:
            lev_pts = 3
        elif interest_coverage >= 5:
            lev_pts = 2
        elif interest_coverage >= 2:
            lev_pts = 1
    else:
        lev_pts = 2  # no interest expense → likely no debt → clean balance sheet

    # 5. Owner-operator / founder alignment (max 3)
    #    Sweet spot: insider ownership 5-25%. Proxy: cluster-buy = confirmed buying.
    insider_pts = 2 if insider else 1  # 1pt base; 2pt with confirmed insider buys

    # 6. Revenue vintage ≥ 3 years (max 2) — hard gate on score per rubric
    vintage_pts = 2 if revenue_years >= 3 else (1 if revenue_years == 2 else 0)

    # LLM sub-metrics: moat_source=4, capital_allocation=2
    llm_pts = int(row.get("q_llm_pts") or 0)

    total = roic_pts + gm_pts + fcf_pts + lev_pts + insider_pts + vintage_pts + llm_pts
    return {"q_points": float(min(total, 25))}


# ---------------------------------------------------------------------------
# Misunderstanding  (0-25)
# ---------------------------------------------------------------------------
# Sub-metric maxima: analyst_coverage=3, stacked_biases=4, forced_seller=4,
#   estimate_dispersion=2, catalyst=2 → quant max=15;
#   LLM adds expectations_gap=6, narrative_divergence=4 → full max=25.

def score_misunderstanding(row: dict) -> dict:
    si_pct = row.get("short_interest_pct")
    coverage = row.get("coverage_count")
    dispersion = row.get("analyst_dispersion")
    activist = bool(row.get("activist_13d"))
    events: list[str] = json.loads(row.get("change_events_180d") or "[]")

    def _valid(v) -> bool:
        return v is not None and not (isinstance(v, float) and math.isnan(v))

    # 1. Articulable expectations gap (max 6): LLM → 0

    # 2. Analyst coverage ≤ 10 / orphaned (max 3)
    if _valid(coverage):
        if coverage <= 5:
            cov_pts = 3
        elif coverage <= 10:
            cov_pts = 2
        elif coverage <= 20:
            cov_pts = 1
        else:
            cov_pts = 0
    else:
        cov_pts = 1  # unknown → partial credit (small-caps often undercovered)

    # 3. Stacked behavioral biases (max 4): ≥2 of anchoring, limited-attention,
    #    availability, index-orphaning, narrative-break. 1pt per bias up to 4.
    biases = 0
    if _valid(si_pct) and si_pct > 0.10:
        biases += 1  # forced-selling narrative / anchoring
    if activist:
        biases += 1  # index-orphaning from overhang
    if events:
        biases += 1  # narrative break from corporate event
    if _valid(coverage) and coverage <= 10:
        biases += 1  # limited-attention from orphan coverage
    bias_pts = min(biases, 4)

    # 4. Forced-seller dynamic still operative (max 4)
    forced_pts = 0
    if activist:
        forced_pts += 2
    if _valid(si_pct):
        if si_pct > 0.15:
            forced_pts += 2
        elif si_pct > 0.08:
            forced_pts += 1
    forced_pts = min(forced_pts, 4)

    # 5. Narrative ↔ fundamentals divergence (max 4): LLM → 0

    # 6. Estimate dispersion high (max 2)
    disp_pts = 0
    if _valid(dispersion):
        if dispersion > 0.5:
            disp_pts = 2
        elif dispersion > 0.2:
            disp_pts = 1

    # 7. Catalyst identifiable within 12-24mo (max 2)
    catalyst_pts = 2 if events else 0

    # LLM sub-metrics: expectations_gap=6, narrative_divergence=4
    llm_pts = int(row.get("m_llm_pts") or 0)

    total = cov_pts + bias_pts + forced_pts + disp_pts + catalyst_pts + llm_pts
    return {"m_points": float(min(total, 25))}


# ---------------------------------------------------------------------------
# Self-Knowledge  (0-10)
# ---------------------------------------------------------------------------
# Sub-metric maxima:
#   understandable=3  (SIC complexity + segments)
#   circle=2          (sector in SP's wheelhouse)
#   sbc_alignment=2   (SBC/rev proxy for incentive clarity)
#   track_record=2    (IPO age → filing depth)
#   liquidity=1       (market cap ≥ $500M)
#   → quant max=10; LLM adds pre_mortem=4 → full max capped at 10.

def score_self_knowledge(row: dict) -> dict:
    complexity = row.get("sk_business_complexity")
    excluded = bool(row.get("sk_excluded"))
    market_cap = row.get("market_cap")
    sbc_ratio = row.get("sbc_ratio")
    ipo_years_ago = row.get("ipo_years_ago")

    def _valid(v) -> bool:
        return v is not None and not (isinstance(v, float) and math.isnan(float(v)))

    # 1. Business understandable in plain English (max 3)
    if _valid(complexity):
        understandable_pts = round(3.0 * (1.0 - float(complexity)))
    else:
        understandable_pts = 2  # unknown → partial credit

    # 2. Circle of competence — hard REJECT sectors score 0 (max 2)
    circle_pts = 0 if excluded else 2

    # 3. Incentive alignment via SBC/revenue (max 2)
    #    Low SBC = management earns via equity aligned to long-term value
    #    High SBC = dilutive / harder to model true EPS; reduces SK
    if _valid(sbc_ratio):
        sbc_f = float(sbc_ratio)
        if sbc_f <= 0.05:
            sbc_pts = 2   # < 5% — well-aligned, easy to model
        elif sbc_f <= 0.15:
            sbc_pts = 1   # 5-15% — moderate dilution
        else:
            sbc_pts = 0   # > 15% — heavy comp, earnings hard to underwrite
    else:
        sbc_pts = 1  # unknown → partial credit

    # 4. Track-record depth: years public ↔ volume of SEC filings to diligence (max 2)
    if _valid(ipo_years_ago):
        yrs = float(ipo_years_ago)
        if yrs >= 10:
            vintage_pts = 2  # seasoned — 10+ annual reports available
        elif yrs >= 5:
            vintage_pts = 1  # adolescent — limited but usable history
        else:
            vintage_pts = 0  # recent IPO / SPAC — too little history
    else:
        vintage_pts = 1  # assume mature (most SMID-cap names are seasoned)

    # 5. Liquidity / sizing compatibility (max 1)
    size_pts = 1 if (_valid(market_cap) and float(market_cap) >= 500_000_000) else 0

    # LLM sub-metrics: pre_mortem=4 (overrides quant floor; capped at 10 total)
    llm_pts = int(row.get("sk_llm_pts") or 0)

    total = understandable_pts + circle_pts + sbc_pts + vintage_pts + size_pts + llm_pts
    return {"sk_points": float(min(total, 10))}


# ---------------------------------------------------------------------------
# Stoic Point Fit  (0-10)
# ---------------------------------------------------------------------------
# Sub-metric maxima: market_cap_band=2, sector_clean=2 → quant=4;
#   LLM adds name_similarity=4, respected_investor=2 → full max=10.

_SMID_LOW  = 500_000_000     # $500M
_SMID_HIGH = 15_000_000_000  # $15B

_SECTOR_EXCLUSION_KEYWORDS = {
    "Healthcare", "Energy", "EV charging", "Bitcoin mining", "Quantum", "Fintech SPAC",
}


def score_stoic_fit(row: dict) -> dict:
    market_cap = row.get("market_cap")
    excluded = bool(row.get("sk_excluded"))
    exclusion_reasons: list[str] = json.loads(row.get("sk_exclusion_reasons") or "[]")
    reasons: list[str] = []

    # 1. Name-similarity to past Stoic longs (max 4): LLM → 0

    # 2. Market cap in $500M-$15B SMID band (max 2)
    if market_cap is not None:
        mc = float(market_cap)
        if _SMID_LOW <= mc <= _SMID_HIGH:
            cap_pts = 2
            reasons.append(f"Cap ${mc/1e9:.1f}B — within $0.5B-$15B SMID band (+2)")
        elif mc < _SMID_LOW:
            cap_pts = 0
            reasons.append(f"Cap ${mc/1e6:.0f}M — below $500M floor, too illiquid for sizing (0)")
        else:
            cap_pts = 0
            reasons.append(f"Cap ${mc/1e9:.1f}B — above $15B ceiling, less SMID mis-coverage (0)")
    else:
        cap_pts = 0
        reasons.append("Market cap unavailable — cannot confirm SMID band (0)")

    # 3. Sector not on excluded list (max 2)
    sector_excluded = excluded and any(
        any(kw in r for kw in _SECTOR_EXCLUSION_KEYWORDS) for r in exclusion_reasons
    )
    if sector_excluded:
        sector_pts = 0
        reasons.append(f"Sector excluded: {', '.join(exclusion_reasons)} (0)")
    else:
        sector_pts = 2
        reasons.append("Sector within SP investment universe (+2)")

    # 4. Respected special-situations / quality investor overlap (max 2): 13F data → 0

    # LLM sub-metrics: name_similarity=4, respected_investor=2
    llm_pts = int(row.get("spf_llm_pts") or 0)
    if llm_pts:
        reasons.append(f"LLM similarity/investor overlap: +{llm_pts}")

    total = cap_pts + sector_pts + llm_pts
    score = float(min(total, 10))
    return {
        "spf_score": score,
        "spf_reasoning": "; ".join(reasons) if reasons else "No data",
    }


# ---------------------------------------------------------------------------
# Aggregator
# ---------------------------------------------------------------------------

def _quality_grade_from_pts(q_pts: float) -> tuple[str, float]:
    """Derive quality_grade and quality_score_0_to_1 from q_points (0-25)."""
    thresholds = [
        (23, "A+", 1.0), (20, "A",  0.917), (18, "A-", 0.833),
        (16, "B+", 0.75), (14, "B",  0.667), (12, "B-", 0.583),
        (10, "C+", 0.5),  (8,  "C",  0.417), (6,  "C-", 0.333),
        (4,  "D+", 0.25), (2,  "D",  0.167),
    ]
    for pts, grade, score in thresholds:
        if q_pts >= pts:
            return grade, score
    return "F", 0.0


def compute_sp_score(row: dict) -> dict:
    """
    Compute all 5 component scores and return a dict with:
      ce_score, q_points, m_points, sk_points, spf_score,
      red_flag_penalty, sp_score (0-100), final_action.
    Also overrides quality_grade/quality_score_0_to_1 from q_points so the
    displayed grade always matches the actual scoring rubric.
    """
    ce  = score_change_event(row)
    q   = score_quality(row)
    m   = score_misunderstanding(row)
    sk  = score_self_knowledge(row)
    spf = score_stoic_fit(row)

    red_flag = float(row.get("red_flag_penalty") or 0.0)

    sp_total = (
        ce["ce_score"] + q["q_points"] + m["m_points"]
        + sk["sk_points"] + spf["spf_score"]
        - red_flag
    )
    sp_total = round(max(0.0, min(sp_total, 100.0)), 2)

    action = sp_final_action(sp_total, q["q_points"], bool(row.get("sk_excluded")), red_flag)

    quality_grade, quality_score = _quality_grade_from_pts(q["q_points"])

    return {
        **ce, **q, **m, **sk, **spf,
        "red_flag_penalty": red_flag,
        "sp_score": sp_total,
        "final_action": action,
        "quality_grade": quality_grade,
        "quality_score_0_to_1": quality_score,
    }
