"""
SP Score LLM Enrichment — Stage 3 of the pipeline.

Scores all LLM sub-metrics per ticker using:
  1. Perplexity Sonar   → grounded news/catalyst context
  2. Claude Sonnet      → structured sub-metric scoring (JSON)

Writes results to:
  - data/ticker_annotations.json  (consumed by pipeline.py on next run)
  - DuckDB factor_scores          (updates sp_score + analyst_notes)

Run order:
    python -m sp_score.screen.daily      [tickers...]
    python -m sp_score.screen.pipeline   [tickers...]
    python -m sp_score.screen.sp_enrich  [tickers...]

sp_enrich re-runs pipeline internally to refresh sp_score in the DB.

Usage:
    python -m sp_score.screen.sp_enrich HGV PFGC EVLV
    python -m sp_score.screen.sp_enrich          # all tickers in DB
"""
from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path

import polars as pl
from dotenv import load_dotenv
from loguru import logger

from sp_score.data.perplexity import fetch_news_context
from sp_score.data.store import Store
from sp_score.factors.self_knowledge.factors import KNOWN_LONGS
from sp_score.llm.ensemble import SPEnrichmentOutput
from sp_score.llm.prompts import build_sp_enrichment_prompt
from sp_score.llm.router import get_router

load_dotenv(Path(__file__).parents[3] / ".env")

DB_PATH = Path(__file__).parents[3] / "data" / "screen.duckdb"
ANNOTATIONS_PATH = Path(__file__).parents[3] / "data" / "ticker_annotations.json"

# Concurrency guard — EDGAR + Perplexity + LLM, keep polite
_SEM = asyncio.Semaphore(4)


# ---------------------------------------------------------------------------
# Annotations I/O
# ---------------------------------------------------------------------------

def _load_annotations() -> dict:
    if ANNOTATIONS_PATH.exists():
        try:
            raw = json.loads(ANNOTATIONS_PATH.read_text())
            return raw
        except Exception:
            return {}
    return {}


def _save_annotations(data: dict) -> None:
    ANNOTATIONS_PATH.write_text(json.dumps(data, indent=2))


# ---------------------------------------------------------------------------
# Single-model LLM call (no ensemble overhead for structured scoring)
# ---------------------------------------------------------------------------

async def _call_enrichment_model(
    router, prompt: str
) -> SPEnrichmentOutput | None:
    for model in ("refiner", "synth-fast", "longctx", "extractor"):
        try:
            resp = await router.acompletion(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=1200,
            )
            raw = resp.choices[0].message.content
            data = json.loads(raw)
            return SPEnrichmentOutput.model_validate(data)
        except Exception as e:
            logger.warning(f"Enrichment model {model} failed: {e}")
            continue
    return None


# ---------------------------------------------------------------------------
# Per-ticker enrichment
# ---------------------------------------------------------------------------

async def _enrich_ticker(router, row: dict) -> dict | None:
    ticker = row["ticker"]
    async with _SEM:
        # 1. Fetch news context (Perplexity) — runs concurrently with nothing blocking
        company_name = row.get("company_name") or ticker
        news_ctx = await fetch_news_context(ticker, company_name)

        # 2. Build prompt
        events = json.loads(row.get("change_events_180d") or "[]")
        exclusion_reasons = json.loads(row.get("sk_exclusion_reasons") or "[]")

        prompt = build_sp_enrichment_prompt(
            ticker=ticker,
            company_name=company_name,
            peer_group=row.get("peer_group", ""),
            roic=row.get("roic"),
            fcf_margin=row.get("fcf_margin"),
            gross_margin=row.get("gross_margin"),
            revenue_cagr_3y=row.get("revenue_cagr_3y"),
            short_interest_pct=row.get("short_interest_pct"),
            coverage_count=row.get("coverage_count"),
            change_events=events,
            activist_13d=bool(row.get("activist_13d")),
            insider_buy=bool(row.get("insider_cluster_buy")),
            sk_excluded=bool(row.get("sk_excluded")),
            exclusion_reasons=exclusion_reasons,
            news_context=news_ctx,
            known_longs=KNOWN_LONGS,
        )

        # 3. Score
        result = await _call_enrichment_model(router, prompt)
        if result is None:
            logger.error(f"{ticker}: all enrichment models failed")
            return None

        logger.info(
            f"{ticker}: CE={result.ce_llm_pts}/9 Q={result.q_llm_pts}/6 "
            f"M={result.m_llm_pts}/10 SK={result.sk_llm_pts}/4 SPF={result.spf_llm_pts}/6"
        )
        return {"ticker": ticker, "result": result, "news_ctx": news_ctx}


# ---------------------------------------------------------------------------
# Main enrichment runner
# ---------------------------------------------------------------------------

async def enrich(
    tickers: list[str] | None = None,
    skip_excluded: bool = True,
) -> pl.DataFrame:
    """
    Load latest scored rows, run LLM enrichment, write annotations + re-run pipeline.
    Returns updated DataFrame with refreshed sp_scores.
    """
    router = get_router()

    with Store(DB_PATH) as store:
        df = store.query_factor_scores(asof_date=date.today())

    if df.is_empty():
        logger.warning("No rows for today — run daily.py then pipeline.py first")
        return df

    rows = df.to_dicts()
    if tickers:
        upper = {t.upper() for t in tickers}
        rows = [r for r in rows if r["ticker"] in upper]

    if skip_excluded:
        before = len(rows)
        rows = [r for r in rows if not r.get("sk_excluded")]
        logger.info(f"Skipping {before - len(rows)} SK-excluded tickers")

    logger.info(f"Enriching {len(rows)} tickers with LLM sub-metric scoring")

    # Run all tickers concurrently (semaphore limits actual concurrency)
    raw_results = await asyncio.gather(
        *[_enrich_ticker(router, r) for r in rows],
        return_exceptions=True,
    )

    # Load existing annotations to merge into
    annotations = _load_annotations()

    enriched_tickers: list[str] = []
    for item in raw_results:
        if isinstance(item, Exception) or item is None:
            continue

        ticker = item["ticker"]
        result: SPEnrichmentOutput = item["result"]
        news_ctx: str = item["news_ctx"]

        # Build rationale string for analyst notes
        combined = result.combined_rationale
        notes = result.analyst_notes
        if combined and notes:
            full_notes = f"{notes}\n\n---\n{combined}"
        else:
            full_notes = notes or combined

        # Write to annotations.json — preserves any manual overrides
        ann = annotations.get(ticker, {})
        # Only overwrite LLM pts if they're not already manually set at a higher value
        for field, val in [
            ("ce_llm_pts", result.ce_llm_pts),
            ("q_llm_pts", result.q_llm_pts),
            ("m_llm_pts", result.m_llm_pts),
            ("sk_llm_pts", result.sk_llm_pts),
            ("spf_llm_pts", result.spf_llm_pts),
        ]:
            # Manual annotation takes precedence if it's explicitly set higher
            current = ann.get(field, 0)
            ann[field] = max(int(current), val)

        if full_notes:
            ann["analyst_notes"] = full_notes
        if result.quality_rationale:
            ann["quality_rationale"] = result.quality_rationale

        annotations[ticker] = ann
        enriched_tickers.append(ticker)

    _save_annotations(annotations)
    logger.info(f"Saved annotations for {len(enriched_tickers)} tickers")

    # Re-run pipeline to update sp_scores in DB with new LLM pts
    if enriched_tickers:
        logger.info("Re-running pipeline to update SP Scores with LLM enrichment...")
        from sp_score.screen.pipeline import run_pipeline
        result_df = await run_pipeline(tickers=enriched_tickers, persist=True)
        return result_df

    return df


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    tickers = sys.argv[1:] or None
    result = asyncio.run(enrich(tickers))
    print(result)
