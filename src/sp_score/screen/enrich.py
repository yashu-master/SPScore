"""
LLM enrichment pass: takes scored rows from daily.py and adds rationale + final_action.

.. deprecated::
    Superseded by sp_enrich.py, which uses the full 5-component SP Score rubric.
    This module is kept for backwards compatibility with run_universe.py imports.
    Use ``python -m sp_score.screen.sp_enrich`` for new runs.

Usage:
    python -m sp_score.screen.enrich HGV PFGC CMCSA
"""
from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path

import polars as pl
from dotenv import load_dotenv
from loguru import logger

from sp_score.data.store import Store
from sp_score.llm.ensemble import LLMOutput, ensemble_score
from sp_score.llm.prompts import build_scoring_prompt
from sp_score.llm.router import get_router

load_dotenv(Path(__file__).parents[3] / ".env")

DB_PATH = Path(__file__).parents[3] / "data" / "screen.duckdb"

# Only enrich tickers that passed quality gate
QUALITY_GATE_RANK = 3  # B+ = index 5 in GRADE_ORDER, but use grade string check


def _passes_gate(row: dict) -> bool:
    from sp_score.factors.quality.grading import GRADE_RANK
    grade = row.get("quality_grade", "D")
    return GRADE_RANK.get(grade, 0) >= GRADE_RANK["B+"]


async def _enrich_one(router, row: dict) -> dict:
    ticker = row["ticker"]
    events = json.loads(row.get("change_events_180d") or "[]")

    # P1 prompt — anonymized, safe for Groq/Cerebras/Gemini
    prompt_p1 = build_scoring_prompt(
        ticker=ticker,
        quality_grade=row.get("quality_grade", "D"),
        quality_score=row.get("quality_score_0_to_1") or 0.0,
        misunderstanding_grade=row.get("misunderstanding_grade"),
        misunderstanding_score=row.get("misunderstanding_score_0_to_1"),
        short_interest_pct=row.get("short_interest_pct"),
        analyst_dispersion=row.get("analyst_dispersion"),
        coverage_count=row.get("coverage_count"),
        change_events=events,
        peer_group=row.get("peer_group", ""),
        roic=row.get("roic"),
        fcf_margin=row.get("fcf_margin"),
        revenue_cagr_3y=row.get("revenue_cagr_3y"),
        anonymize=True,
    )

    # P0 prompt — real ticker, refiner only (GitHub Models, no-training guarantee)
    prompt_p0 = build_scoring_prompt(
        ticker=ticker,
        quality_grade=row.get("quality_grade", "D"),
        quality_score=row.get("quality_score_0_to_1") or 0.0,
        misunderstanding_grade=row.get("misunderstanding_grade"),
        misunderstanding_score=row.get("misunderstanding_score_0_to_1"),
        short_interest_pct=row.get("short_interest_pct"),
        analyst_dispersion=row.get("analyst_dispersion"),
        coverage_count=row.get("coverage_count"),
        change_events=events,
        peer_group=row.get("peer_group", ""),
        roic=row.get("roic"),
        fcf_margin=row.get("fcf_margin"),
        revenue_cagr_3y=row.get("revenue_cagr_3y"),
        anonymize=False,
    )

    try:
        output: LLMOutput = await ensemble_score(router, prompt_p1, prompt_p0)
        return {
            **row,
            "quality_rationale": output.quality_rationale,
            "llm_final_action": output.final_action,
            "one_paragraph_summary": output.one_paragraph_summary,
            "self_knowledge_excluded": output.self_knowledge_excluded,
            "exclusion_reasons": json.dumps(output.exclusion_reasons),
        }
    except Exception as e:
        logger.error(f"{ticker} enrichment failed: {e}")
        return row


async def enrich(tickers: list[str] | None = None) -> pl.DataFrame:
    """
    Load latest scored rows from DuckDB, run LLM ensemble on qualifying tickers,
    print enriched results.
    """
    router = get_router()

    with Store(DB_PATH) as store:
        df = store.query_factor_scores(asof_date=date.today())

    if df.is_empty():
        logger.warning("No rows for today — run daily.py first")
        return df

    rows = df.to_dicts()
    if tickers:
        upper = {t.upper() for t in tickers}
        rows = [r for r in rows if r["ticker"] in upper]

    qualifying = [r for r in rows if _passes_gate(r)]
    rejected = [r for r in rows if not _passes_gate(r)]

    logger.info(
        f"Enriching {len(qualifying)} qualifying tickers "
        f"({len(rejected)} rejected at quality gate)"
    )

    enriched = await asyncio.gather(*[_enrich_one(router, r) for r in qualifying])

    all_rows = list(enriched) + rejected
    result = pl.DataFrame(all_rows)

    print("\n=== SP Score Results ===\n")
    display = result.select([
        c for c in [
            "ticker", "quality_grade", "misunderstanding_grade",
            "llm_final_action", "one_paragraph_summary",
        ] if c in result.columns
    ]).sort("quality_grade")
    print(display)
    return result


if __name__ == "__main__":
    import sys
    tickers = sys.argv[1:] or None
    asyncio.run(enrich(tickers))
