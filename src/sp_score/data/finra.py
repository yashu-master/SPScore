"""
FINRA short-interest fetcher.

Pulls bi-monthly short-interest data from the FINRA OTC/equity API.
Short interest as a % of float is used as a Misunderstanding signal.
"""
from __future__ import annotations

import httpx
from loguru import logger

_EXCHANGE_URL = "https://api.finra.org/data/group/exchange/name/equityShortInterest"
_OTC_URL = "https://api.finra.org/data/group/otcMarket/name/equityShortInterest"
_FIELDS = "symbolCode,shortInterestQty,settlementDate,averageDailyShareVolume"
_HEADERS = {"Accept": "application/json"}


async def _query(url: str, ticker: str) -> dict | None:
    params = {
        "limit": 2,
        "fields": _FIELDS,
        "compareFilters": f"symbolCode:eq:{ticker}",
    }
    async with httpx.AsyncClient(headers=_HEADERS, timeout=15.0) as client:
        r = await client.get(url, params=params)
        if r.status_code == 200:
            data = r.json()
            return data[0] if data else None
    return None


async def fetch_short_interest(ticker: str) -> dict | None:
    """
    Return the most recent FINRA short interest record for a ticker.
    Tries exchange-listed first, then OTC.
    Returns {"short_interest_qty": int, "settlement_date": str,
             "avg_daily_volume": float} or None.
    """
    upper = ticker.upper()
    for url in (_EXCHANGE_URL, _OTC_URL):
        try:
            rec = await _query(url, upper)
            if rec:
                return {
                    "short_interest_qty": int(rec.get("shortInterestQty", 0)),
                    "settlement_date": rec.get("settlementDate", ""),
                    "avg_daily_volume": float(rec.get("averageDailyShareVolume") or 0),
                }
        except Exception as e:
            logger.debug(f"FINRA query failed ({url}): {e}")
    return None


def short_interest_pct(short_qty: int, float_shares: float) -> float | None:
    """short interest as % of float."""
    if not float_shares or float_shares <= 0:
        return None
    return short_qty / float_shares
