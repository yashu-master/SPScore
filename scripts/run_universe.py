"""
SP Score Universe Runner
========================
Part 1 Deliverable — Stoic Point Capital 2026 Summer Intern Project

Run this script on any list of SMID-cap tickers to produce a ranked SP Score report.
Results are saved to data/universe_results_YYYYMMDD.csv and docs/ranked_report.md.

Usage:
    python scripts/run_universe.py                        # uses tickers.txt in project root
    python scripts/run_universe.py TICKER1 TICKER2 ...   # explicit list
    python scripts/run_universe.py --file my_tickers.txt # custom file

Re-run next month:
    1. Update tickers.txt with the new universe
    2. Run this script
    3. Read docs/ranked_report.md for the top 10 + rationale

Architecture:
    Stage 1 (EDGAR fundamentals) → Quality z-score → peer grade  [weight: 0.45]
    Stage 2 (FINRA + yfinance + FMP) → Misunderstanding signals → peer grade  [weight: 0.40]
    Stage 3 (EDGAR submissions) → Self-Knowledge exclusions + archetype detection  [weight: 0.15]
    Stage 4 (LLM ensemble) → Qualitative rationale + final_action
    Output → ranked CSV + markdown report
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date
from pathlib import Path

# Ensure src/ is on the path when running as a script
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from loguru import logger
from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[1] / ".env")

# Default universe — the 30-name intern list
DEFAULT_TICKERS = [
    "OMDA", "ZVIA", "NAVN", "MRLN", "BFLY", "GO", "ALKT", "TTAN", "WLTH",
    "ETOR", "ALIT", "RSKD", "XPOF", "OWLT", "GDYN", "BETR", "LPTH", "CSHR",
    "EXFY", "SNAP", "TTD", "NCNO", "WEAV", "MOB", "VERX", "WEST", "REAL",
    "RENT", "SFIX", "IAC",
]


def load_tickers_from_file(path: str) -> list[str]:
    p = Path(path)
    if p.suffix in (".xlsx", ".xls"):
        import pandas as pd
        df = pd.read_excel(p, header=None)
        return [str(v).strip().upper() for v in df.iloc[:, 0].dropna() if str(v).strip()]
    lines = p.read_text().strip().splitlines()
    return [line.strip().upper() for line in lines if line.strip() and not line.startswith("#")]


async def run(tickers: list[str]) -> None:
    from sp_score.screen.daily import screen
    from sp_score.screen.pipeline import run_pipeline
    from sp_score.screen.enrich import enrich

    logger.info(f"Running SP Score on {len(tickers)} tickers: {tickers}")

    # Stage 1 + 2: Quality + Misunderstanding
    logger.info("Stage 1/2: Quality + Misunderstanding screen...")
    await screen(tickers, persist=True)

    # Stage 3: Self-Knowledge + composite scoring
    logger.info("Stage 3: Self-Knowledge + composite scoring...")
    result = await run_pipeline(tickers, persist=True)
    logger.info(f"\n{result}")

    # Stage 4 (optional): LLM enrichment — requires API keys
    logger.info("Stage 4: LLM enrichment (skipping if no API keys)...")
    try:
        enriched = await enrich(tickers)
        logger.success(f"LLM enrichment complete for {len(enriched)} rows")
    except Exception as e:
        logger.warning(f"LLM enrichment skipped: {e}")

    # Export results
    from sp_score.data.store import Store
    DB_PATH = Path(__file__).parents[1] / "data" / "screen.duckdb"
    with Store(DB_PATH) as store:
        df = store.query_factor_scores(asof_date=date.today())

    if df.is_empty():
        logger.warning("No results to export.")
        return

    out_dir = Path(__file__).parents[1] / "data"
    out_dir.mkdir(exist_ok=True)
    csv_path = out_dir / f"universe_results_{date.today().isoformat()}.csv"
    df.write_csv(str(csv_path))
    logger.success(f"Results saved to {csv_path}")

    _write_markdown_report(df.to_pandas(), tickers)


def _write_markdown_report(df, tickers: list[str]) -> None:
    import pandas as pd
    import json

    docs_dir = Path(__file__).parents[1] / "docs"
    docs_dir.mkdir(exist_ok=True)
    report_path = docs_dir / "ranked_report.md"

    lines = [
        f"# SP Score Universe Screen",
        f"**Run date:** {date.today().isoformat()}  ",
        f"**Universe:** {len(tickers)} tickers  ",
        f"**Screen:** Quality gate (≥B+) → Misunderstanding → Self-Knowledge → Composite",
        "",
        "---",
        "",
        "## Summary Table",
        "",
        "| # | Ticker | Q Grade | M Grade | SK Grade | Composite | Final Action | Excluded |",
        "|---|--------|---------|---------|----------|-----------|--------------|----------|",
    ]

    sort_col = "composite_score" if "composite_score" in df.columns else "quality_score_0_to_1"
    df_sorted = df.sort_values(sort_col, ascending=False) if sort_col in df.columns else df

    for i, (_, row) in enumerate(df_sorted.iterrows(), 1):
        ticker = row.get("ticker", "—")
        qg = row.get("quality_grade", "—") or "—"
        mg = row.get("misunderstanding_grade", "—") or "—"
        skg = row.get("sk_grade", "—") or "—"
        comp = row.get("composite_letter", "—") or "—"
        action = row.get("final_action", "—") or "—"
        excl = "YES" if row.get("sk_excluded") else "no"
        lines.append(f"| {i} | **{ticker}** | {qg} | {mg} | {skg} | {comp} | {action} | {excl} |")

    lines += ["", "---", "", "## Top 10 — Quant Rationale", ""]

    for i, (_, row) in enumerate(df_sorted.head(10).iterrows(), 1):
        ticker = row.get("ticker", "—")
        q = row.get("quality_score_0_to_1", 0) or 0
        m = row.get("misunderstanding_score_0_to_1", 0) or 0
        sk = row.get("sk_score_0_to_1", 0) or 0
        composite = row.get("composite_score", 0) or 0
        roic = row.get("roic")
        fcf = row.get("fcf_margin")
        events_raw = row.get("change_events_180d")
        events = json.loads(events_raw) if isinstance(events_raw, str) else []
        excl_raw = row.get("sk_exclusion_reasons")
        excl_reasons = json.loads(excl_raw) if isinstance(excl_raw, str) else []
        rationale = row.get("one_paragraph_summary") or row.get("quality_rationale") or ""

        lines.append(f"### {i}. {ticker}")
        lines.append(f"- **Composite:** {composite:.2f} | Q={q:.2f} M={m:.2f} SK={sk:.2f}")
        if roic:
            lines.append(f"- **ROIC:** {roic*100:.1f}%")
        if fcf:
            lines.append(f"- **FCF Margin:** {fcf*100:.1f}%")
        if events:
            lines.append(f"- **Change events (180d):** {', '.join(events)}")
        if excl_reasons:
            lines.append(f"- **Exclusion reasons:** {', '.join(excl_reasons)}")
        if rationale:
            lines.append(f"- **LLM rationale:** {rationale}")
        lines.append("")

    lines += [
        "---",
        "",
        "## Excluded Names",
        "",
        "| Ticker | Reason |",
        "|--------|--------|",
    ]

    for _, row in df.iterrows():
        if row.get("sk_excluded"):
            excl_raw = row.get("sk_exclusion_reasons")
            excl_reasons = json.loads(excl_raw) if isinstance(excl_raw, str) else []
            lines.append(f"| {row.get('ticker', '—')} | {'; '.join(excl_reasons)} |")

    report_path.write_text("\n".join(lines))
    logger.success(f"Markdown report saved to {report_path}")


def main():
    parser = argparse.ArgumentParser(description="SP Score Universe Runner")
    parser.add_argument("tickers", nargs="*", help="Ticker symbols (space-separated)")
    parser.add_argument("--file", "-f", help="Path to ticker file (.txt or .xlsx)")
    args = parser.parse_args()

    if args.tickers:
        tickers = [t.upper() for t in args.tickers]
    elif args.file:
        tickers = load_tickers_from_file(args.file)
    else:
        tickers = DEFAULT_TICKERS

    logger.info(f"Universe: {tickers}")
    asyncio.run(run(tickers))


if __name__ == "__main__":
    main()
