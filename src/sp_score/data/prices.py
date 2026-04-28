"""
Market price and valuation fetcher.

Retrieves current price, market cap, and EV/EBITDA from a free quotes API.
Used for the Stoic Point Fit (SPF) size check and valuation context.
"""
from __future__ import annotations

import asyncio
from loguru import logger


def _sync_yf_info(ticker: str) -> dict:
    import yfinance as yf  # lazy import — optional dep
    t = yf.Ticker(ticker)
    info = t.info
    # Guard against silent failures (yfinance returns empty dict on throttle)
    if not info or "regularMarketPrice" not in info:
        return {}
    return info


async def fetch_price_info(ticker: str) -> dict | None:
    """
    Return {market_cap, float_shares} via yfinance (run in thread to avoid blocking).
    Returns None if yfinance is unavailable or throttled.
    """
    loop = asyncio.get_event_loop()
    try:
        info = await loop.run_in_executor(None, _sync_yf_info, ticker)
        if not info:
            return None
        mc = info.get("marketCap")
        fs = info.get("floatShares") or info.get("sharesOutstanding")
        si_pct = info.get("shortPercentOfFloat")
        if not mc:
            return None
        return {
            "market_cap": float(mc),
            "float_shares": float(fs) if fs else None,
            "short_interest_pct": float(si_pct) if si_pct else None,
        }
    except ImportError:
        logger.warning("yfinance not installed — market cap unavailable")
        return None
    except Exception as e:
        logger.debug(f"{ticker} yfinance error: {e}")
        return None


def compute_ev(
    market_cap: float, total_debt: float, cash: float
) -> float:
    return market_cap + total_debt - cash


def compute_ev_ebitda(
    market_cap: float,
    total_debt: float,
    cash: float,
    ebit: float,
) -> float | None:
    """EV / EBIT as EBITDA proxy (conservative; ignores D&A)."""
    if not ebit or ebit <= 0:
        return None
    ev = compute_ev(market_cap, total_debt, cash)
    if ev <= 0:
        return None
    return ev / ebit
