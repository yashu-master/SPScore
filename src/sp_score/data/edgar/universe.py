"""
Universe loader: resolves tickers to EDGAR CIKs using the SEC company-tickers JSON.

Caches the mapping locally so repeated runs don't re-fetch.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from loguru import logger

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_cache: dict[str, int] | None = None


async def load_cik_map(cache_path: Path | None = None) -> dict[str, int]:
    """Return {TICKER: cik} mapping. Fetches from SEC once and caches to disk."""
    global _cache
    if _cache is not None:
        return _cache

    if cache_path and cache_path.exists():
        data = json.loads(cache_path.read_text())
        logger.debug("CIK map loaded from cache")
    else:
        ua = os.environ.get(
            "SEC_EDGAR_USER_AGENT", "Stoic Point Capital research@stoicpointcapital.com"
        )
        async with httpx.AsyncClient(
            headers={"User-Agent": ua}, timeout=30.0
        ) as client:
            r = await client.get(TICKERS_URL)
            r.raise_for_status()
            data = r.json()
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(data))
            logger.info(f"CIK map cached to {cache_path}")

    _cache = {v["ticker"].upper(): int(v["cik_str"]) for v in data.values()}
    return _cache


def reset_cache() -> None:
    global _cache
    _cache = None
