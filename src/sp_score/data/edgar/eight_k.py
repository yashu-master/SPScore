"""
8-K filing fetcher and item-level parser.

Downloads recent 8-K filings for a CIK and extracts filed item codes
(e.g., 1.01 = entry into material agreement, 5.02 = director/officer change).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

ITEM_RE = re.compile(
    r"(?im)^\s*Item\s+(?P<num>\d{1,2}\.\d{2})\s*[\.\:\-]?\s*(?P<title>[^\n]{0,200})"
)

CHANGE_EVENT_ITEMS: dict[str, str] = {
    "1.01": "MaterialDefinitiveAgreement",
    "1.02": "TerminationOfMaterialAgreement",
    "1.03": "Bankruptcy",
    "2.01": "CompletionOfAcquisitionOrDisposition",  # mergers, divestitures
    "2.02": "ResultsOfOperations",
    "2.05": "RestructuringCharges",
    "3.02": "UnregisteredEquitySales",
    "4.02": "NonRelianceOnPriorFinancials",  # restatement signal
    "5.02": "DepartureOfDirectorsOrOfficers",  # CEO change
    "5.03": "AmendmentsToArticles",
    "5.07": "ShareholderVote",
    "8.01": "OtherEvents",
}


@dataclass
class EightKItem:
    item_num: str
    title: str
    body: str


def parse_8k(html_or_text: str) -> list[EightKItem]:
    text = (
        BeautifulSoup(html_or_text, "lxml").get_text("\n")
        if "<html" in html_or_text.lower()
        else html_or_text
    )
    matches = list(ITEM_RE.finditer(text))
    out: list[EightKItem] = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append(
            EightKItem(
                item_num=m.group("num"),
                title=m.group("title").strip(),
                body=text[m.end() : end].strip(),
            )
        )
    return out


def detect_change_events(items: list[EightKItem]) -> list[dict]:
    return [
        {
            "item": it.item_num,
            "category": CHANGE_EVENT_ITEMS[it.item_num],
            "title": it.title,
            "snippet": it.body[:1500],
        }
        for it in items
        if it.item_num in CHANGE_EVENT_ITEMS
    ]
