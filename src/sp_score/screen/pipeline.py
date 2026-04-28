"""
Final composite scoring pipeline: Quality + Misunderstanding + Self-Knowledge +
Change Event + Stoic Point Fit → SP Score (0-100).

Action bands (see factors/scoring.py):
  85-100  BUY_CANDIDATE
  70-84   DEEP_DIVE
  55-69   WATCH
  40-54   MONITOR
  <40     REJECT

Usage:
    python -m sp_score.screen.pipeline HGV PFGC CMCSA
"""
from __future__ import annotations

import asyncio
import json
import math
from datetime import date
from pathlib import Path

import polars as pl
from loguru import logger

from sp_score.data.edgar.client import EdgarClient
from sp_score.data.store import Store
from sp_score.factors.scoring import compute_sp_score
from sp_score.factors.self_knowledge.factors import (
    SelfKnowledgeInput,
    compute_self_knowledge,
    ipo_years_ago_from_submissions,
    sbc_ratio_from_facts,
)

DB_PATH = Path(__file__).parents[3] / "data" / "screen.duckdb"
ANNOTATIONS_PATH = Path(__file__).parents[3] / "data" / "ticker_annotations.json"


def _load_annotations() -> dict:
    if ANNOTATIONS_PATH.exists():
        try:
            raw = json.loads(ANNOTATIONS_PATH.read_text())
            return {k: v for k, v in raw.items() if not k.startswith("_")}
        except Exception:
            return {}
    return {}


def _resolve_annotation(ann: dict) -> dict:
    """
    Convert annotation to enriched-row fields.

    Supports two formats:
      1. Simple 0-10 llm_scores (from AI output) — auto-converted to sub-metric pts
      2. Direct sub-metric fields (ce_llm_pts, q_llm_pts, etc.) — used as-is
      3. ce_sub_metrics (0-3 each from CE deep-dive) — takes precedence over llm_scores.change_event
    """
    resolved: dict = {}

    ls = ann.get("llm_scores", {})
    if ls:
        # Scale 0-10 scores to internal LLM sub-metric maximums
        resolved["q_llm_pts"]   = round(float(ls.get("quality", 0)) / 10 * 6)
        resolved["m_llm_pts"]   = round(float(ls.get("misunderstanding", 0)) / 10 * 10)
        resolved["ce_llm_pts"]  = round(float(ls.get("change_event", 0)) / 10 * 9)
        resolved["sk_llm_pts"]  = round(float(ls.get("self_knowledge", 0)) / 10 * 4)
        resolved["spf_llm_pts"] = round(float(ls.get("stoic_fit", 0)) / 10 * 6)
        rfp = float(ls.get("red_flag_penalty", 0))
        if rfp > 0:
            resolved["red_flag_penalty"] = rfp

    # Direct sub-metric fields override the llm_scores conversion
    for field in ("ce_llm_pts", "q_llm_pts", "m_llm_pts", "sk_llm_pts", "spf_llm_pts", "red_flag_penalty"):
        if field in ann:
            resolved[field] = ann[field]

    # CE deep-dive sub-metrics override llm_scores.change_event
    ce_sub = ann.get("ce_sub_metrics", {})
    if ce_sub:
        ce_pts = (
            int(ce_sub.get("hidden_value_pts", 0))
            + int(ce_sub.get("catalyst_clock_pts", 0))
            + int(ce_sub.get("restructuring_pts", 0))
        )
        resolved["ce_llm_pts"] = min(ce_pts, 9)

    # CE event tags
    if ann.get("ce_extra_tags"):
        resolved["_ce_extra_tags"] = ann["ce_extra_tags"]

    # Text fields
    notes_parts = []
    if ann.get("analyst_notes"):
        notes_parts.append(ann["analyst_notes"])
    if ann.get("ce_deep_dive_notes"):
        notes_parts.append(f"CE: {ann['ce_deep_dive_notes']}")
    if ann.get("key_change_event"):
        notes_parts.append(f"Change event: {ann['key_change_event']}")
    if ann.get("why_misunderstood"):
        notes_parts.append(f"Misunderstanding: {ann['why_misunderstood']}")
    if ann.get("next_90_day_tests"):
        tests = ann["next_90_day_tests"]
        notes_parts.append("90-day tests: " + " | ".join(tests))
    if ann.get("key_risks"):
        notes_parts.append("Key risks: " + " | ".join(ann["key_risks"]))
    if notes_parts:
        resolved["analyst_notes"] = "\n\n".join(notes_parts)

    return resolved

# Composite weights
_W_QUALITY = 0.45
_W_MISUNDERSTANDING = 0.40
_W_SELF_KNOWLEDGE = 0.15

# Composite score thresholds for final_action
_THRESHOLD_BUY = 0.625   # ≥ A-
_THRESHOLD_DEEP = 0.500  # ≥ B+
_THRESHOLD_WATCH = 0.375 # ≥ B

QUALITY_GATE = "B+"


def _composite_score(q: float, m: float, sk: float) -> float:
    return _W_QUALITY * q + _W_MISUNDERSTANDING * m + _W_SELF_KNOWLEDGE * sk


def _final_action(
    quality_grade: str,
    sk_excluded: bool,
    composite: float,
) -> str:
    if sk_excluded or GRADE_RANK.get(quality_grade, 0) < GRADE_RANK[QUALITY_GATE]:
        return "REJECT"
    if composite >= _THRESHOLD_BUY:
        return "BUY_CANDIDATE"
    if composite >= _THRESHOLD_DEEP:
        return "DEEP_DIVE"
    if composite >= _THRESHOLD_WATCH:
        return "WATCH"
    return "REJECT"


def _composite_letter(score: float) -> str:
    thresholds = [
        (0.875, "A+"), (0.750, "A"), (0.625, "A-"),
        (0.500, "B+"), (0.375, "B"), (0.250, "B-"),
        (0.125, "C+"), (0.050, "C"),
    ]
    for t, g in thresholds:
        if score >= t:
            return g
    return "D"


def _pillar_dispersion(q: float, m: float, sk: float) -> float:
    vals = [q, m, sk]
    mean = sum(vals) / 3
    return round(math.sqrt(sum((v - mean) ** 2 for v in vals) / 3), 4)


async def _fetch_sk_signals(
    edgar: EdgarClient,
    row: dict,
) -> dict:
    """Fetch SBC ratio and IPO years from EDGAR for one ticker."""
    cik = row.get("cik")
    if not cik:
        return {}
    try:
        facts, sub = await asyncio.gather(
            edgar.company_facts(cik),
            edgar.submissions(cik),
        )
        latest_fy = date.today().year - 1
        sbc_ratio = sbc_ratio_from_facts(facts.get("facts", {}), latest_fy)
        ipo_years = ipo_years_ago_from_submissions(sub)
        num_segments = 1  # EDGAR category field is filer size, not segment count
        return {
            "sbc_ratio": sbc_ratio,
            "ipo_years_ago": ipo_years,
            "num_segments": num_segments,
            "sic": int(sub.get("sic", 0) or 0),
            "company_name": sub.get("name", row.get("ticker", "")),
            "sic_description": sub.get("sicDescription", ""),
        }
    except Exception as e:
        logger.debug(f"{row.get('ticker')} SK signals fetch: {e}")
        return {}


async def run_pipeline(
    tickers: list[str] | None = None,
    asof: date | None = None,
    persist: bool = True,
) -> pl.DataFrame:
    """
    Load today's quality+misunderstanding scores, compute Self-Knowledge,
    produce composite final scores, and persist.
    """
    with Store(DB_PATH) as store:
        df = store.query_factor_scores(asof_date=asof or date.today())

    if df.is_empty():
        logger.warning("No rows found — run daily.py first")
        return df

    rows = df.to_dicts()
    if tickers:
        upper = {t.upper() for t in tickers}
        rows = [r for r in rows if r["ticker"] in upper]

    # Fetch SK signals for all tickers concurrently
    async with EdgarClient() as edgar:
        sk_tasks = [_fetch_sk_signals(edgar, r) for r in rows]
        sk_signals_list = await asyncio.gather(*sk_tasks, return_exceptions=True)

    annotations = _load_annotations()

    final_rows: list[dict] = []
    for row, sk_signals in zip(rows, sk_signals_list):
        ticker = row["ticker"]
        if isinstance(sk_signals, Exception):
            sk_signals = {}

        events = json.loads(row.get("change_events_180d") or "[]")
        sic = sk_signals.get("sic") or int(row.get("peer_group", "SIC0").replace("SIC", "0") + "00" if row.get("peer_group") else 0)

        sk_input = SelfKnowledgeInput(
            ticker=ticker,
            sic=sic,
            company_name=sk_signals.get("company_name", ticker),
            revenue_years=3,  # passed quality gate → has ≥3yr revenue
            sic_description=sk_signals.get("sic_description", ""),
            sbc_ratio=sk_signals.get("sbc_ratio"),
            ipo_years_ago=sk_signals.get("ipo_years_ago"),
            num_segments=sk_signals.get("num_segments", 1),
            change_events_180d=events,
            activist_13d=bool(row.get("activist_13d")),
            insider_cluster_buy=bool(row.get("insider_cluster_buy")),
        )
        sk_result = compute_self_knowledge(sk_input)

        sk_score = sk_result.score_0_to_1
        q_score = row.get("quality_score_0_to_1") or 0.0
        m_score = row.get("misunderstanding_score_0_to_1") or 0.0
        composite = _composite_score(q_score, m_score, sk_score)
        letter = _composite_letter(composite)
        dispersion = _pillar_dispersion(q_score, m_score, sk_score)

        # Build enriched row for SP Score computation
        enriched = {
            **row,
            "sk_excluded": sk_result.excluded,
            "sk_exclusion_reasons": json.dumps(sk_result.exclusion_reasons),
            "sk_grade": sk_result.grade,
            "sk_score_0_to_1": sk_score,
            "sk_business_complexity": sk_result.business_complexity,
            "sk_archetype_tags": json.dumps(sk_result.archetype_tags),
            "composite_score": round(composite, 4),
            "composite_letter": letter,
            "pillar_dispersion": dispersion,
            "revenue_years": 3,
            # SK sub-metric inputs for scoring
            "sbc_ratio": sk_signals.get("sbc_ratio"),
            "ipo_years_ago": sk_signals.get("ipo_years_ago"),
        }

        # Merge per-ticker annotations
        ann = annotations.get(ticker, {})
        if ann:
            resolved = _resolve_annotation(ann)
            ce_extra = resolved.pop("_ce_extra_tags", [])
            if ce_extra:
                existing_tags = json.loads(enriched.get("sk_archetype_tags") or "[]")
                enriched["sk_archetype_tags"] = json.dumps(list(set(existing_tags + ce_extra)))
            enriched.update(resolved)

        # Compute 5-component SP Score (0-100)
        sp_result = compute_sp_score(enriched)
        enriched.update(sp_result)  # adds ce_score, q_points, m_points, sk_points, spf_score, sp_score, final_action

        final_rows.append(enriched)

    result_df = pl.DataFrame(final_rows)

    if persist:
        with Store(DB_PATH) as store:
            store.upsert_factor_scores(result_df)

    display_cols = [
        "ticker", "quality_grade", "misunderstanding_grade",
        "sk_grade", "final_action",
        "sp_score", "ce_score", "q_points", "m_points", "sk_points", "spf_score",
        "composite_letter", "composite_score", "sk_exclusion_reasons",
    ]
    out = result_df.select([c for c in display_cols if c in result_df.columns])
    return out.sort("sp_score", descending=True)


if __name__ == "__main__":
    import sys
    tickers = sys.argv[1:] or None
    result = asyncio.run(run_pipeline(tickers))
    print(result)
