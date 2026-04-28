"""
Analyst estimate fetcher: coverage count, EPS dispersion, and price targets.

Uses a free financial data API. Returns empty data gracefully if the API key
is absent or the request fails so downstream scoring degrades instead of errors.
"""
from __future__ import annotations

import os

import httpx
from loguru import logger

_FMP_BASE = "https://financialmodelingprep.com/api/v3"


def _fmp_key() -> str | None:
    return os.environ.get("FMP_API_KEY") or None


async def _fmp_get(path: str, params: dict) -> list | None:
    key = _fmp_key()
    if not key:
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"{_FMP_BASE}{path}", params={**params, "apikey": key}
            )
            if r.status_code == 200:
                data = r.json()
                return data if isinstance(data, list) else None
    except Exception as e:
        logger.debug(f"FMP error {path}: {e}")
    return None


async def fetch_analyst_estimates(ticker: str) -> dict | None:
    """
    Return {dispersion, coverage_count} from FMP analyst estimates.
    dispersion = (eps_high - eps_low) / |eps_avg|, normalised to be
    scale-invariant. Returns None if FMP_API_KEY unset or no data.
    """
    rows = await _fmp_get(f"/analyst-estimates/{ticker}", {"limit": 4})
    if not rows:
        return None

    # Use the most recent forward estimate
    rec = rows[0]
    eps_avg = rec.get("estimatedEpsAvg") or 0.0
    eps_high = rec.get("estimatedEpsHigh") or 0.0
    eps_low = rec.get("estimatedEpsLow") or 0.0
    n = rec.get("numberAnalystEstimatedEps") or 0

    dispersion: float | None = None
    if abs(eps_avg) > 0.01 and eps_high != eps_low:
        dispersion = (eps_high - eps_low) / abs(eps_avg)

    return {
        "dispersion": dispersion,
        "coverage_count": int(n) if n else None,
    }


async def fetch_analyst_recommendations(ticker: str) -> dict | None:
    """
    Return {coverage_count} from FMP recommendation consensus.
    Falls back to this if estimate endpoint has no count.
    """
    rows = await _fmp_get(f"/analyst-stock-recommendations/{ticker}", {"limit": 1})
    if not rows:
        return None
    rec = rows[0]
    total = sum(
        rec.get(k, 0) or 0
        for k in ("strongBuy", "buy", "hold", "sell", "strongSell")
    )
    return {"coverage_count": total or None}
