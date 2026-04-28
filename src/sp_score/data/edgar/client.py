"""
Async HTTP client for the SEC EDGAR REST API.

Rate-limited to 10 req/s per SEC fair-access policy. Set SEC_EDGAR_USER_AGENT in .env.
"""
from __future__ import annotations

import asyncio
import os
import time

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

SEC_UA = os.environ.get(
    "SEC_EDGAR_USER_AGENT", "Stoic Point Capital research@stoicpointcapital.com"
)
HEADERS = {"User-Agent": SEC_UA, "Accept-Encoding": "gzip, deflate"}


class EdgarClient:
    """Async EDGAR client respecting SEC's 10 req/sec fair-access limit."""

    def __init__(self, max_concurrency: int = 5, rps: int = 8):
        self._sem = asyncio.Semaphore(max_concurrency)
        self._min_interval = 1.0 / rps
        self._last = 0.0
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            headers=HEADERS, timeout=30.0, follow_redirects=True
        )

    async def _throttle(self) -> None:
        async with self._lock:
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.monotonic()

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(min=1, max=20))
    async def get(self, url: str, params: dict | None = None) -> httpx.Response:
        async with self._sem:
            await self._throttle()
            r = await self._client.get(url, params=params)
            r.raise_for_status()
            return r

    async def submissions(self, cik: int) -> dict:
        return (
            await self.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        ).json()

    async def company_facts(self, cik: int) -> dict:
        return (
            await self.get(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
            )
        ).json()

    async def company_concept(
        self, cik: int, tag: str, taxonomy: str = "us-gaap"
    ) -> dict:
        return (
            await self.get(
                f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{taxonomy}/{tag}.json"
            )
        ).json()

    async def fulltext_search(
        self,
        q: str,
        forms: list[str] | str | None = None,
        ciks: list[str] | str | None = None,
        startdt: str | None = None,
        enddt: str | None = None,
        size: int = 100,
    ) -> dict:
        params: dict = {"q": q, "size": size}
        if forms:
            params["forms"] = ",".join(forms) if isinstance(forms, list) else forms
        if ciks:
            params["ciks"] = ",".join(ciks) if isinstance(ciks, list) else ciks
        if startdt and enddt:
            params.update({"dateRange": "custom", "startdt": startdt, "enddt": enddt})
        return (
            await self.get("https://efts.sec.gov/LATEST/search-index", params=params)
        ).json()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> EdgarClient:
        return self

    async def __aexit__(self, *_) -> None:
        await self.aclose()
