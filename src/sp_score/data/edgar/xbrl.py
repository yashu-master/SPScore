"""
XBRL structured-data parser for EDGAR company-facts JSON.

Extracts annual financial statement line items (revenue, EBIT, FCF, etc.)
from the nested concept→unit→filings structure returned by the EDGAR API.
"""
from __future__ import annotations

from typing import Any

ANNUAL_FORMS = {"10-K", "10-K405", "10-KT"}

# Fallback tag lists per fundamental field (first match wins)
FIELD_TAGS: dict[str, list[str]] = {
    "revenue": [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueGoodsNet",
        "RevenueFromContractWithCustomerExcludingAssessedTaxAbstract",
    ],
    "gross_profit": ["GrossProfit"],
    "ebit": ["OperatingIncomeLoss"],
    "interest_expense": [
        "InterestExpense",
        "InterestExpenseDebt",
        "InterestAndDebtExpense",
    ],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsForCapitalImprovements",
        "CapitalExpendituresIncurredButNotYetPaid",
    ],
    "assets": ["Assets"],
    "equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "current_debt": [
        "LongTermDebtCurrent",
        "ShortTermBorrowings",
        "NotesPayableCurrent",
    ],
    "cash": [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashAndCashEquivalents",
        "CashCashEquivalentsAndShortTermInvestments",
    ],
}


def _extract_annual(facts: dict[str, Any], tags: list[str]) -> dict[int, float]:
    """Return {fiscal_year: value} for the first tag that has annual 10-K data."""
    for tag in tags:
        entries = (
            facts.get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", [])
        )
        annual: dict[int, float] = {}
        for e in entries:
            if e.get("form") in ANNUAL_FORMS and e.get("fp") == "FY" and "fy" in e:
                # Keep the filing with the largest val for duplicate FY entries
                fy = int(e["fy"])
                if fy not in annual or e["val"] > annual[fy]:
                    annual[fy] = float(e["val"])
        if annual:
            return annual
    return {}


def extract_fundamentals_by_fy(facts: dict[str, Any]) -> dict[int, dict[str, float]]:
    """
    Extract annual fundamentals from SEC XBRL companyfacts payload.
    Returns {fiscal_year: {field: value}} for years that have at least revenue + assets.
    """
    field_data = {field: _extract_annual(facts, tags) for field, tags in FIELD_TAGS.items()}

    # Only process years where we have the two most critical fields
    valid_fy = set(field_data["revenue"]) & set(field_data["assets"])

    result: dict[int, dict[str, float]] = {}
    for fy in sorted(valid_fy):
        lt_debt = field_data["long_term_debt"].get(fy, 0.0)
        curr_debt = field_data["current_debt"].get(fy, 0.0)
        result[fy] = {
            "fy": fy,
            "revenue": field_data["revenue"].get(fy, float("nan")),
            "gross_profit": field_data["gross_profit"].get(fy, float("nan")),
            "ebit": field_data["ebit"].get(fy, float("nan")),
            "interest_expense": abs(field_data["interest_expense"].get(fy, 0.0)),
            "pretax_income": field_data["pretax_income"].get(fy, float("nan")),
            "income_tax": field_data["income_tax"].get(fy, float("nan")),
            "net_income": field_data["net_income"].get(fy, float("nan")),
            "cfo": field_data["cfo"].get(fy, float("nan")),
            "capex": abs(field_data["capex"].get(fy, 0.0)),
            "assets": field_data["assets"].get(fy, float("nan")),
            "equity": field_data["equity"].get(fy, float("nan")),
            "total_debt": lt_debt + curr_debt,
            "cash": field_data["cash"].get(fy, 0.0),
        }
    return result
