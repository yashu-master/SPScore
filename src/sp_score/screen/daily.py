"""
Daily SMID-cap Quality + Misunderstanding screen.

Usage:
    python -m sp_score.screen.daily HGV PFGC CMCSA GDDY
"""
from __future__ import annotations

import asyncio
import json
import math
from datetime import date, timedelta
from pathlib import Path

import polars as pl
from loguru import logger

from sp_score.data.analyst import fetch_analyst_estimates, fetch_analyst_recommendations
from sp_score.data.edgar.client import EdgarClient
from sp_score.data.edgar.eight_k import detect_change_events, parse_8k
from sp_score.data.edgar.form4 import detect_cluster_buy
from sp_score.data.edgar.events import detect_activist_13d
from sp_score.data.edgar.universe import load_cik_map
from sp_score.data.edgar.xbrl import extract_fundamentals_by_fy
from sp_score.data.finra import fetch_short_interest, short_interest_pct
from sp_score.data.prices import compute_ev_ebitda, fetch_price_info
from sp_score.data.store import Store
from sp_score.factors.misunderstanding.factors import (
    MisunderstandingSignals,
    compute_misunderstanding_scores,
)
from sp_score.factors.quality.factors import FundamentalsFY, compute_revenue_cagr
from sp_score.factors.quality.grading import (
    GRADE_RANK,
    grade_from_percentile,
    peer_z,
    percentile_rank,
    winsorise,
)

DB_PATH = Path(__file__).parents[3] / "data" / "screen.duckdb"
CIK_CACHE = Path(__file__).parents[3] / "data" / "cik_map.json"

QUALITY_GATE = "B+"

# Quality metrics: (field_name, higher_is_better)
_Q_METRICS: list[tuple[str, bool]] = [
    ("roic", True),
    ("gross_profit_to_assets", True),
    ("fcf_margin", True),
    ("gross_margin", True),
    ("cfo_to_assets", True),
    ("revenue_cagr_3y", True),
    ("accruals", False),
    ("interest_coverage", True),
]


# ---------------------------------------------------------------------------
# Quality fetching
# ---------------------------------------------------------------------------

async def _fetch_quality(
    edgar: EdgarClient, ticker: str, cik: int
) -> dict | None:
    try:
        facts, sub = await asyncio.gather(
            edgar.company_facts(cik),
            edgar.submissions(cik),
        )
        by_fy = extract_fundamentals_by_fy(facts.get("facts", {}))
        if not by_fy:
            logger.warning(f"{ticker}: no XBRL fundamentals")
            return None

        sic_raw = str(sub.get("sic", "0000"))
        peer_group = f"SIC{sic_raw[:2]}"

        fund_list = [
            FundamentalsFY(**d)
            for d in sorted(by_fy.values(), key=lambda x: x["fy"])
        ]
        latest = fund_list[-1]
        ic = latest.interest_coverage
        return {
            "ticker": ticker.upper(),
            "cik": cik,
            "asof_date": date.today(),
            "peer_group": peer_group,
            "roic": latest.roic,
            "gross_profit_to_assets": latest.gross_profit_to_assets,
            "fcf_margin": latest.fcf_margin,
            "gross_margin": latest.gross_margin,
            "interest_coverage": min(ic, 50.0) if not math.isnan(ic) else float("nan"),
            "cfo_to_assets": latest.cfo_to_assets,
            "accruals": latest.accruals,
            "revenue_cagr_3y": compute_revenue_cagr(fund_list),
            # carry through for misunderstanding EV calc
            "_total_debt": latest.total_debt,
            "_cash": latest.cash,
            "_ebit": latest.ebit,
            "_sub": sub,
        }
    except Exception as e:
        logger.error(f"{ticker} quality fetch: {e}")
        return None


def _compute_quality_scores(rows: list[dict]) -> list[dict]:
    df = pl.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows])
    scored: list[dict] = []

    for row in rows:
        pg = row["peer_group"]
        peers_df = df.filter(pl.col("peer_group") == pg)

        z_parts: list[float] = []
        for field_name, higher_better in _Q_METRICS:
            val = row[field_name]
            if math.isnan(val):
                continue
            peer_vals = [
                v for v in peers_df[field_name].to_list()
                if isinstance(v, float) and not math.isnan(v)
            ]
            z = peer_z(val, peer_vals)
            if not math.isnan(z):
                z_parts.append(z if higher_better else -z)

        composite_z = winsorise(sum(z_parts) / len(z_parts)) if z_parts else float("nan")
        scored.append({**row, "qmj_quality_z": composite_z})

    all_z = [r["qmj_quality_z"] for r in scored if not math.isnan(r["qmj_quality_z"])]
    result: list[dict] = []
    for row in scored:
        z = row["qmj_quality_z"]
        p = percentile_rank(z, all_z) if not math.isnan(z) else float("nan")
        result.append({
            **row,
            "quality_grade": grade_from_percentile(p),
            "quality_score_0_to_1": p if not math.isnan(p) else 0.0,
        })
    return result


# ---------------------------------------------------------------------------
# Misunderstanding fetching
# ---------------------------------------------------------------------------

async def _fetch_8k_events(
    edgar: EdgarClient, cik: int, ticker: str
) -> list[str]:
    """Return list of change-event category strings from 8-Ks in last 180 days."""
    since = (date.today() - timedelta(days=180)).isoformat()
    try:
        res = await edgar.fulltext_search(
            q=ticker, forms=["8-K"],
            startdt=since, enddt=date.today().isoformat(),
            size=10,
        )
        events: list[str] = []
        for hit in res.get("hits", {}).get("hits", []):
            acc = hit["_source"].get("adsh", "")
            ciks_in_hit = hit["_source"].get("ciks", [])
            if str(cik) not in [str(c) for c in ciks_in_hit]:
                continue
            primary = hit["_source"].get("file_date", "")
            # Fetch the filing index to get the actual 8-K document
            try:
                acc_clean = acc.replace("-", "")
                idx_url = (
                    f"https://www.sec.gov/Archives/edgar/data/{cik}"
                    f"/{acc_clean}/{acc}-index.htm"
                )
                r = await edgar.get(idx_url)
                # Find the primary 8-K document link
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(r.text, "lxml")
                for link in soup.find_all("a", href=True):
                    href = link["href"]
                    if href.endswith(".htm") and "8k" in href.lower():
                        doc_url = f"https://www.sec.gov{href}"
                        doc_r = await edgar.get(doc_url)
                        items = parse_8k(doc_r.text)
                        for ev in detect_change_events(items):
                            events.append(ev["category"])
                        break
            except Exception:
                continue
        return list(set(events))
    except Exception as e:
        logger.debug(f"{ticker} 8-K fetch: {e}")
        return []


async def _fetch_misunderstanding(
    edgar: EdgarClient,
    row: dict,
) -> MisunderstandingSignals:
    ticker = row["ticker"]
    cik = row["cik"]
    sub = row.get("_sub", {})

    # Run independent fetches concurrently
    price_task = asyncio.create_task(fetch_price_info(ticker))
    analyst_task = asyncio.create_task(fetch_analyst_estimates(ticker))
    events_task = asyncio.create_task(_fetch_8k_events(edgar, cik, ticker))
    form4_task = asyncio.create_task(
        detect_cluster_buy(edgar, cik, sub, window_days=30)
    )
    activist_task = asyncio.create_task(
        detect_activist_13d(edgar, cik, ticker, since_days=365)
    )

    price_data, analyst_data, events, cluster_buy, activist = await asyncio.gather(
        price_task, analyst_task, events_task, form4_task, activist_task,
        return_exceptions=True,
    )

    # Short interest pct — sourced from yfinance (shortPercentOfFloat)
    si_pct: float | None = None
    if isinstance(price_data, dict):
        si_pct = price_data.get("short_interest_pct")

    # Analyst dispersion + coverage
    dispersion: float | None = None
    coverage: int | None = None
    if isinstance(analyst_data, dict) and analyst_data:
        dispersion = analyst_data.get("dispersion")
        coverage = analyst_data.get("coverage_count")
    if coverage is None:
        recs = await fetch_analyst_recommendations(ticker)
        if isinstance(recs, dict):
            coverage = recs.get("coverage_count")

    # EV/EBITDA
    ev_ebitda: float | None = None
    if isinstance(price_data, dict) and price_data:
        mc = price_data.get("market_cap")
        if mc:
            ev_ebitda = compute_ev_ebitda(
                mc,
                row.get("_total_debt", 0.0) or 0.0,
                row.get("_cash", 0.0) or 0.0,
                row.get("_ebit", float("nan")) or float("nan"),
            )

    mc = price_data.get("market_cap") if isinstance(price_data, dict) else None
    sig = MisunderstandingSignals(
        ticker=ticker,
        peer_group=row["peer_group"],
        short_interest_pct=si_pct,
        analyst_dispersion=dispersion,
        coverage_count=coverage,
        ev_ebitda=ev_ebitda,
        insider_cluster_buy=bool(cluster_buy) if not isinstance(cluster_buy, Exception) else False,
        activist_13d=bool(activist) if not isinstance(activist, Exception) else False,
        change_events_180d=events if isinstance(events, list) else [],
    )
    sig._market_cap = mc  # attach for pipeline use
    return sig


# ---------------------------------------------------------------------------
# Main screen runner
# ---------------------------------------------------------------------------

async def screen(
    tickers: list[str], asof: date | None = None, persist: bool = True
) -> pl.DataFrame:
    """
    Full Quality + Misunderstanding screen.
    Misunderstanding is scored across ALL tickers for valid peer z-scores.
    Quality gate (B+) is enforced only at the final_action step in pipeline.py.
    """
    cik_map = await load_cik_map(CIK_CACHE)
    quality_rows: list[dict] = []

    async with EdgarClient() as edgar:
        for ticker in tickers:
            cik = cik_map.get(ticker.upper())
            if cik is None:
                logger.warning(f"{ticker}: CIK not found")
                continue
            row = await _fetch_quality(edgar, ticker, cik)
            if row:
                quality_rows.append(row)

    if not quality_rows:
        return pl.DataFrame()

    scored_quality = _compute_quality_scores(quality_rows)

    gate_rank = GRADE_RANK[QUALITY_GATE]
    n_pass = sum(1 for r in scored_quality if GRADE_RANK.get(r["quality_grade"], 0) >= gate_rank)
    logger.info(
        f"Quality gate: {n_pass} pass (≥{QUALITY_GATE}), "
        f"{len(scored_quality) - n_pass} reject"
    )

    # Fetch misunderstanding signals for ALL tickers so z-scores are peer-relative
    m_signals: list[MisunderstandingSignals] = []
    if scored_quality:
        async with EdgarClient() as edgar:
            tasks = [_fetch_misunderstanding(edgar, r) for r in scored_quality]
            m_signals = await asyncio.gather(*tasks)

    m_scored = compute_misunderstanding_scores(list(m_signals))
    m_by_ticker = {r["ticker"]: r for r in m_scored}

    # Map market_cap from MisunderstandingSignals (attached as _market_cap)
    mc_by_ticker = {
        s.ticker: getattr(s, "_market_cap", None) for s in m_signals
        if isinstance(s, MisunderstandingSignals)
    }

    # Merge into final rows
    final_rows: list[dict] = []
    for row in scored_quality:
        t = row["ticker"]
        m = m_by_ticker.get(t, {})
        clean = {k: v for k, v in row.items() if not k.startswith("_")}
        final_rows.append({
            **clean,
            "market_cap": mc_by_ticker.get(t),
            "short_interest_pct": m.get("short_interest_pct"),
            "analyst_dispersion": m.get("analyst_dispersion"),
            "coverage_count": m.get("coverage_count"),
            "ev_ebitda": m.get("ev_ebitda"),
            "insider_cluster_buy": m.get("insider_cluster_buy", False),
            "activist_13d": m.get("activist_13d", False),
            "change_events_180d": json.dumps(m.get("change_events_180d") or []),
            "misunderstanding_z": m.get("misunderstanding_z"),
            "misunderstanding_grade": m.get("misunderstanding_grade"),
            "misunderstanding_score_0_to_1": m.get("misunderstanding_score_0_to_1"),
        })

    result_df = pl.DataFrame(final_rows)

    if persist:
        with Store(DB_PATH) as store:
            store.upsert_factor_scores(result_df)

    display_cols = [
        "ticker", "quality_grade", "quality_score_0_to_1",
        "misunderstanding_grade", "misunderstanding_score_0_to_1",
        "short_interest_pct", "analyst_dispersion", "coverage_count",
        "change_events_180d",
    ]
    return (
        result_df
        .select([c for c in display_cols if c in result_df.columns])
        .sort("quality_score_0_to_1", descending=True)
    )


if __name__ == "__main__":
    import sys

    tickers = sys.argv[1:] or ["HGV", "PFGC", "CMCSA", "GDDY", "PRGO"]
    result = asyncio.run(screen(tickers))
    print(result)
