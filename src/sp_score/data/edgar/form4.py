"""
Form 4 insider-transaction fetcher.

Detects cluster buying — multiple insiders purchasing shares within a 90-day window —
which is used as a positive signal in the Misunderstanding pillar.
"""
from __future__ import annotations

from datetime import date, timedelta

from loguru import logger

from sp_score.data.edgar.client import EdgarClient


def _recent_form4s(
    submissions: dict, days_back: int = 30
) -> list[dict]:
    """Extract Form 4 filings within the last `days_back` days from submissions data."""
    cutoff = (date.today() - timedelta(days=days_back)).isoformat()
    rec = submissions.get("filings", {}).get("recent", {})
    forms = rec.get("form", [])
    filed_dates = rec.get("filingDate", [])
    accessions = rec.get("accessionNumber", [])
    primaries = rec.get("primaryDocument", [])

    return [
        {"filed": filed, "accession": acc, "primary": doc}
        for form, filed, acc, doc in zip(forms, filed_dates, accessions, primaries)
        if form == "4" and filed >= cutoff
    ]


async def _is_purchase(
    edgar: EdgarClient, cik: int, accession: str, primary_doc: str
) -> bool:
    """Return True if Form 4 contains at least one open-market purchase (code P)."""
    acc_clean = accession.replace("-", "")
    url = (
        f"https://www.sec.gov/Archives/edgar/data/{cik}"
        f"/{acc_clean}/{primary_doc}"
    )
    try:
        r = await edgar.get(url)
        return "<transactionCode>P</transactionCode>" in r.text
    except Exception as e:
        logger.debug(f"Form 4 fetch failed {accession}: {e}")
        return False


async def detect_cluster_buy(
    edgar: EdgarClient,
    cik: int,
    submissions: dict,
    window_days: int = 30,
    min_purchase_filings: int = 2,
) -> bool:
    """
    Return True if >= min_purchase_filings distinct Form 4 purchase filings
    exist within the last window_days days.
    """
    recent = _recent_form4s(submissions, days_back=window_days)
    if len(recent) < min_purchase_filings:
        return False

    purchase_count = 0
    for filing in recent:
        if await _is_purchase(edgar, cik, filing["accession"], filing["primary"]):
            purchase_count += 1
            if purchase_count >= min_purchase_filings:
                return True
    return False
