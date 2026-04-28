"""
Change-event detector for EDGAR 8-K filings.

Scans the 180-day 8-K history for items that signal a catalyst: leadership changes,
M&A, restructurings, strategic reviews, and similar corporate actions.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from loguru import logger

from sp_score.data.edgar.client import EdgarClient

SPINOFF_KEYWORDS = [
    "spin-off",
    "spinoff",
    "spin off",
    "information statement",
    "distribution of",
    "distribution ratio",
    "when-issued",
    "record date",
    "Reverse Morris Trust",
]

LOCKUP_DAYS_RE = re.compile(
    r"(?i)(?:lock[\-\s]?up|lockup).{0,400}?(\d{2,3})\s*(?:days|day)"
)

# Verified CIKs — April 2026
ACTIVIST_CIKS: dict[str, int] = {
    "Pershing Square Capital Management": 1336528,
    "Starboard Value LP": 1517137,
    "Elliott Investment Management": 1791786,  # post-2019
    "Elliott Management Corp (legacy)": 1048445,
    "ValueAct Holdings LP": 1418814,
    "ValueAct Capital Management LP": 1351069,
    "Third Point LLC": 1040273,
    "Greenlight Capital Inc": 1079114,
    "Akre Capital Management LLC": 1112520,
    "Berkshire Hathaway Inc": 1067983,
    "Trian Fund Management GP LLC": 1345472,
    "Trian Partners GP LP": 1345471,
    "JANA Partners LLC": 1159159,
    "Engine No. 1 LLC": 1824018,
    "Ancora Advisors LLC": 1446114,
    "Cevian Capital II GP Ltd": 1365341,
}


async def find_recent_spincos(
    edgar: EdgarClient, days_back: int = 365
) -> list[dict]:
    end = date.today()
    start = end - timedelta(days=days_back)
    res = await edgar.fulltext_search(
        q='"information statement" "spin-off"',
        forms=["10-12B", "10-12B/A", "10"],
        startdt=start.isoformat(),
        enddt=end.isoformat(),
        size=100,
    )
    return [
        {
            "cik": h["_source"].get("ciks", [None])[0],
            "company": h["_source"].get("display_names", [""])[0],
            "form": h["_source"].get("form"),
            "filed": h["_source"].get("file_date"),
            "accession": h["_source"].get("adsh"),
        }
        for h in res.get("hits", {}).get("hits", [])
    ]


def parse_lockup_terms(prospectus_text: str) -> dict:
    days = [int(m.group(1)) for m in LOCKUP_DAYS_RE.finditer(prospectus_text)]
    return {"lockup_days": max(days) if days else None}


def compute_lockup_expiry(ipo_date: datetime, days: int = 180) -> datetime:
    return ipo_date + timedelta(days=days)


async def fetch_activist_13d_filings(
    edgar: EdgarClient, since: str
) -> list[dict]:
    out: list[dict] = []
    for name, cik in ACTIVIST_CIKS.items():
        try:
            sub = await edgar.submissions(cik)
            rec = sub["filings"]["recent"]
            for form, acc, filed, primary in zip(
                rec["form"],
                rec["accessionNumber"],
                rec["filingDate"],
                rec["primaryDocument"],
            ):
                if form in ("SC 13D", "SC 13D/A") and filed >= since:
                    out.append(
                        {
                            "filer": name,
                            "filer_cik": cik,
                            "form": form,
                            "filed": filed,
                            "accession": acc,
                            "url": (
                                f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                                f"{acc.replace('-', '')}/{primary}"
                            ),
                        }
                    )
        except Exception as e:
            logger.debug(f"Activist 13D fetch failed for {name}: {e}")
    return out


async def detect_activist_13d(
    edgar: EdgarClient, cik: int, ticker: str, since_days: int = 365
) -> bool:
    """
    Fast check: search EDGAR fulltext for SC 13D/SC 13G filings that name this
    company's CIK as a subject.  One API call — no per-activist iteration.
    """
    since = (date.today() - timedelta(days=since_days)).isoformat()
    today = date.today().isoformat()
    try:
        res = await edgar.fulltext_search(
            q=f'"{ticker}"',
            forms=["SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A"],
            startdt=since,
            enddt=today,
            size=10,
        )
        hits = res.get("hits", {}).get("hits", [])
        for hit in hits:
            src = hit.get("_source", {})
            subject_ciks = [str(c) for c in src.get("ciks", [])]
            if str(cik) in subject_ciks:
                logger.info(f"Activist SC 13D/G detected for {ticker} (CIK {cik})")
                return True
        return False
    except Exception as e:
        logger.debug(f"{ticker} activist 13D check: {e}")
        return False


async def has_activist_position(
    edgar: EdgarClient, target_cik: int, since_days: int = 365
) -> bool:
    """Check if any known activist has a recent 13D against this company's CIK."""
    since = (date.today() - timedelta(days=since_days)).isoformat()
    try:
        sub = await edgar.submissions(target_cik)
        ticker = (sub.get("tickers") or [""])[0].upper()
        company_name = sub.get("name", "").lower()
    except Exception:
        return False

    for name, act_cik in ACTIVIST_CIKS.items():
        try:
            act_sub = await edgar.submissions(act_cik)
            rec = act_sub["filings"]["recent"]
            for form, filed, primary_doc, accession in zip(
                rec["form"],
                rec["filingDate"],
                rec["primaryDocument"],
                rec["accessionNumber"],
            ):
                if form not in ("SC 13D", "SC 13D/A") or filed < since:
                    continue
                try:
                    acc_clean = accession.replace("-", "")
                    url = (
                        f"https://www.sec.gov/Archives/edgar/data/{act_cik}"
                        f"/{acc_clean}/{primary_doc}"
                    )
                    r = await edgar.get(url)
                    text_lower = r.text.lower()
                    if ticker.lower() in text_lower or company_name[:20] in text_lower:
                        logger.info(f"Activist {name} has 13D touching {ticker}")
                        return True
                except Exception:
                    continue
        except Exception:
            continue
    return False
