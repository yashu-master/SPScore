"""
Perplexity Sonar — grounded news context for LLM enrichment.

Requires PERPLEXITY_API_KEY in .env.  Returns empty string if key absent.
"""
from __future__ import annotations

import os

import httpx
from loguru import logger

_ENDPOINT = "https://api.perplexity.ai/chat/completions"
_MODEL = "sonar"
_MAX_TOKENS = 600


async def fetch_news_context(ticker: str, company_name: str) -> str:
    """
    Ask Perplexity for recent news/catalysts for a ticker.
    Returns a concise text block (≤600 tokens) or empty string on failure.
    """
    api_key = os.environ.get("PERPLEXITY_API_KEY", "")
    if not api_key:
        logger.debug("PERPLEXITY_API_KEY not set — skipping news context")
        return ""

    question = (
        f"What are the most important recent developments for {ticker} ({company_name}) "
        f"stock in the last 12 months? Cover: activist investors or 13D filings, "
        f"management changes, restructuring or spin-off announcements, analyst estimate "
        f"revisions, short-seller reports, and any pending catalysts. Be specific and concise."
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                _ENDPOINT,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": _MODEL,
                    "messages": [{"role": "user", "content": question}],
                    "max_tokens": _MAX_TOKENS,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            logger.debug(f"{ticker} Perplexity: {len(content)} chars")
            return content
    except Exception as e:
        logger.warning(f"{ticker} Perplexity fetch failed: {e}")
        return ""
