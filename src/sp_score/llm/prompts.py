"""
Structured prompt templates for LLM sub-metric scoring.

Each prompt requests a JSON response with numeric scores for a specific pillar
(quality narrative, misunderstanding thesis, change event, Stoic fit).
"""
from __future__ import annotations

import json
import math
from datetime import date

# Hard cap from Cursor rules: 2,000 input tokens per ticker
TOKEN_BUDGET = 2_000


def _fmt(v: float | None, pct: bool = False, decimals: int = 2) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    if pct:
        return f"{v * 100:.1f}%"
    return f"{v:.{decimals}f}"


def build_quality_prompt(
    ticker: str,
    quality_grade: str,
    peer_group: str,
    roic: float | None,
    gross_profit_to_assets: float | None,
    fcf_margin: float | None,
    gross_margin: float | None,
    revenue_cagr_3y: float | None,
    interest_coverage: float | None,
    qmj_quality_z: float | None,
    anonymize: bool = False,
) -> str:
    name = "Company A" if anonymize else ticker
    return f"""You are a fundamental equity analyst at a SMID-cap long/short fund.

Company: {name}  |  Peer group: {peer_group}  |  As of: {date.today()}

QUALITY METRICS (computed from EDGAR XBRL — do not recalculate):
  ROIC:                  {_fmt(roic, pct=True)}
  Gross profit / assets: {_fmt(gross_profit_to_assets, pct=True)}
  FCF margin:            {_fmt(fcf_margin, pct=True)}
  Gross margin:          {_fmt(gross_margin, pct=True)}
  Revenue CAGR 3y:       {_fmt(revenue_cagr_3y, pct=True)}
  Interest coverage:     {_fmt(interest_coverage)}x
  QMJ quality z-score:   {_fmt(qmj_quality_z)}
  Peer-relative grade:   {quality_grade}

Write a 2-3 sentence analyst rationale for this quality grade. Focus on what drives
the grade — the standout strengths or weaknesses vs peers. Be specific, not generic.
Do NOT restate the numbers verbatim. Output only the rationale text."""


def build_scoring_prompt(
    ticker: str,
    quality_grade: str,
    quality_score: float,
    misunderstanding_grade: str | None,
    misunderstanding_score: float | None,
    short_interest_pct: float | None,
    analyst_dispersion: float | None,
    coverage_count: int | None,
    change_events: list[str],
    peer_group: str,
    roic: float | None,
    fcf_margin: float | None,
    revenue_cagr_3y: float | None,
    anonymize: bool = False,
) -> str:
    name = "Company A" if anonymize else ticker
    events_str = ", ".join(change_events) if change_events else "none detected"
    m_grade = misunderstanding_grade or "n/a"
    m_score = _fmt(misunderstanding_score)

    return f"""You are a senior analyst at Stoic Point Capital, a SMID-cap L/S fund.

Evaluate {name} ({peer_group}) using the SP Score framework.

PRE-COMPUTED SCORES (Python pipeline — authoritative, do not override):
  Quality:          {quality_grade}  ({quality_score:.2f} percentile)
  Misunderstanding: {m_grade}  ({m_score} percentile)

KEY METRICS:
  ROIC: {_fmt(roic, pct=True)}  |  FCF margin: {_fmt(fcf_margin, pct=True)}  |  Rev CAGR 3y: {_fmt(revenue_cagr_3y, pct=True)}
  Short interest: {_fmt(short_interest_pct, pct=True)}  |  Analyst dispersion: {_fmt(analyst_dispersion)}  |  Coverage: {coverage_count or "n/a"} analysts
  Change events (180d): {events_str}

STOIC POINT SCORING RULES:
- QUALITY is the gate. Grade < B+ → REJECT immediately regardless of other pillars.
- MISUNDERSTANDING is the alpha source. Boosts +1 step if change event detected.
- SELF-KNOWLEDGE: hard exclusions = Healthcare, Energy, EV charging, quantum, bitcoin mining, fintech SPACs, <3yr revenue.
- Composite weights: Quality 0.30, Misunderstanding 0.50, Self-Knowledge 0.20.

Respond with a JSON object matching this exact schema:
{{
  "quality_rationale": "<2-3 sentences on quality drivers>",
  "misunderstanding_rationale": "<2-3 sentences on mispricing thesis>",
  "self_knowledge_excluded": <true/false>,
  "exclusion_reasons": ["<reason>" ...],
  "self_knowledge_note": "<1 sentence on business clarity and portfolio fit>",
  "one_paragraph_summary": "<4-6 sentence investment memo>",
  "final_action": "<REJECT|WATCH|DEEP_DIVE|BUY_CANDIDATE>"
}}"""


def anonymize_ticker(prompt: str, ticker: str) -> str:
    return prompt.replace(ticker, "Company A").replace(ticker.lower(), "Company A")


def build_sp_enrichment_prompt(
    ticker: str,
    company_name: str,
    peer_group: str,
    roic: float | None,
    fcf_margin: float | None,
    gross_margin: float | None,
    revenue_cagr_3y: float | None,
    short_interest_pct: float | None,
    coverage_count: int | None,
    change_events: list[str],
    activist_13d: bool,
    insider_buy: bool,
    sk_excluded: bool,
    exclusion_reasons: list[str],
    news_context: str,
    known_longs: list[str],
) -> str:
    events_str = ", ".join(change_events) if change_events else "none detected"
    excl_str = f"EXCLUDED ({', '.join(exclusion_reasons)})" if sk_excluded else "in universe"
    longs_str = ", ".join(known_longs) if known_longs else "HGV, PFGC, CMCSA, GDDY, PRGO"
    news_block = news_context.strip() if news_context else "No external news context available."

    return f"""You are a senior portfolio analyst at Stoic Point Capital, a SMID-cap special-situations fund.
Score {ticker} ({company_name}, {peer_group}) on the SP Score sub-metrics below.
Date: {date.today()}

QUANTITATIVE SNAPSHOT (EDGAR-derived):
  ROIC: {_fmt(roic, pct=True)} | FCF margin: {_fmt(fcf_margin, pct=True)} | Gross margin: {_fmt(gross_margin, pct=True)}
  Rev CAGR 3y: {_fmt(revenue_cagr_3y, pct=True)} | Short interest: {_fmt(short_interest_pct, pct=True)}
  Analyst coverage: {coverage_count or "unknown"} | Change events (180d): {events_str}
  Activist 13D: {"yes" if activist_13d else "no"} | Insider cluster buy: {"yes" if insider_buy else "no"}
  SK status: {excl_str}

RECENT NEWS / CATALYSTS (Perplexity-grounded):
{news_block}

STOIC POINT KNOWN LONGS (for name-similarity scoring):
{longs_str}

SCORING RUBRIC — award points only where evidence clearly supports it:

CHANGE EVENT (CE) sub-metrics — max 9 pts total:
  hidden_value_sotp (0-3): Articulable SOTP/asset value not in consensus?
    3=specific SOTP identified with supporting evidence, 2=probable, 1=possible, 0=none
  catalyst_clock (0-3): Concrete catalyst forcing price discovery within 12-24 months?
    3=hard dated catalyst (spin-off close, lock-up expiry, proxy vote), 2=probable, 1=soft, 0=none
  restructuring (0-3): McKinsey-style cost restructuring or operational transformation underway?
    3=confirmed in filings/news, 2=likely, 1=possible, 0=no evidence

QUALITY (Q) sub-metrics — max 6 pts total:
  moat_source (0-4): Competitive moat clearly articulable and defensible?
    4=strong moat with specific evidence (pricing power, switching costs, network effects),
    3=moderate, 2=weak, 1=minimal, 0=commoditized/no moat
  capital_allocation (0-2): Management track record on capital allocation?
    2=excellent (value-accretive buybacks/M&A, no dilutive deals), 1=mixed, 0=poor/dilutive

MISUNDERSTANDING (M) sub-metrics — max 10 pts total:
  expectations_gap (0-6): Specific gap between consensus expectations and likely reality?
    6=highly specific and contrarian gap (e.g. consensus misses recurring rev ramp),
    4=clear gap, 2=moderate, 0=consensus likely correct
  narrative_divergence (0-4): Does the prevailing market narrative contradict fundamentals?
    4=strong divergence (e.g. "melting ice cube" narrative vs growing FCF), 2=moderate, 0=aligned

SELF-KNOWLEDGE (SK) sub-metrics — max 4 pts total:
  pre_mortem (0-4): Can you articulate 3 specific, plausible ways this investment loses money?
    4=3 clear loss paths identified, 2=1-2 paths, 0=cannot articulate loss scenarios

STOIC POINT FIT (SPF) sub-metrics — max 6 pts total:
  name_similarity (0-4): Profile similarity to known Stoic longs listed above?
    4=nearly identical archetype, 3=very similar, 2=moderate overlap, 1=some overlap, 0=different
  investor_overlap (0-2): On a respected special-situations investor's 13F (Greenblatt, Klarman, etc.)?
    2=confirmed overlap, 1=likely, 0=no data

Respond with ONLY valid JSON matching this exact schema (no markdown, no extra keys):
{{
  "ce_hidden_value_pts": <int 0-3>,
  "ce_catalyst_clock_pts": <int 0-3>,
  "ce_restructuring_pts": <int 0-3>,
  "ce_rationale": "<2 sentences explaining CE score>",
  "q_moat_pts": <int 0-4>,
  "q_capital_allocation_pts": <int 0-2>,
  "q_rationale": "<2 sentences explaining Q score>",
  "m_expectations_gap_pts": <int 0-6>,
  "m_narrative_divergence_pts": <int 0-4>,
  "m_rationale": "<2 sentences explaining M score>",
  "sk_premortem_pts": <int 0-4>,
  "sk_rationale": "<2 sentences on SK / loss paths>",
  "spf_name_similarity_pts": <int 0-4>,
  "spf_investor_overlap_pts": <int 0-2>,
  "spf_rationale": "<1 sentence on fit vs SP universe>",
  "analyst_notes": "<4-6 sentence investment memo: event, thesis, expectations gap, catalysts, key risks>",
  "quality_rationale": "<2-3 sentences on quality drivers vs peers>"
}}"""
