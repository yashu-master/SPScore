"""
Quality factor computation: maps raw EDGAR financial ratios to a 0-25 point score.

The seven sub-factors (ROIC, GP/Assets, FCF margin, gross margin, interest coverage,
CFO/Assets, accruals, revenue CAGR) are each scored independently and summed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class FundamentalsFY:
    fy: int
    revenue: float
    gross_profit: float
    ebit: float
    interest_expense: float
    pretax_income: float
    income_tax: float
    net_income: float
    cfo: float
    capex: float
    assets: float
    equity: float
    total_debt: float
    cash: float

    @property
    def gross_profit_to_assets(self) -> float:
        """Novy-Marx 2013 profitability measure."""
        return self.gross_profit / self.assets if self.assets else float("nan")

    @property
    def gross_margin(self) -> float:
        """GMAR per AQR QMJ."""
        return self.gross_profit / self.revenue if self.revenue else float("nan")

    @property
    def cfo_to_assets(self) -> float:
        return self.cfo / self.assets if self.assets else float("nan")

    @property
    def accruals(self) -> float:
        """(Net income - CFO) / Assets. Negative = good (Sloan 1996)."""
        return (self.net_income - self.cfo) / self.assets if self.assets else float("nan")

    @property
    def tax_rate(self) -> float:
        if self.pretax_income and not math.isnan(self.pretax_income):
            return max(min(self.income_tax / self.pretax_income, 0.40), 0.10)
        return 0.21

    @property
    def nopat(self) -> float:
        return self.ebit * (1 - self.tax_rate)

    @property
    def invested_capital(self) -> float:
        return self.equity + self.total_debt - self.cash

    @property
    def roic(self) -> float:
        ic = self.invested_capital
        return self.nopat / ic if ic else float("nan")

    @property
    def fcf(self) -> float:
        return self.cfo - self.capex

    @property
    def fcf_margin(self) -> float:
        return self.fcf / self.revenue if self.revenue else float("nan")

    @property
    def interest_coverage(self) -> float:
        return self.ebit / self.interest_expense if self.interest_expense else float("nan")


def compute_revenue_cagr(fundamentals: list[FundamentalsFY], years: int = 3) -> float:
    """Annualised revenue growth over `years` years. Requires at least years+1 data points."""
    if len(fundamentals) < years + 1:
        return float("nan")
    sorted_f = sorted(fundamentals, key=lambda f: f.fy)
    end = sorted_f[-1]
    start = sorted_f[-(years + 1)]
    if not start.revenue or not end.revenue or start.revenue <= 0 or end.revenue <= 0:
        return float("nan")
    return (end.revenue / start.revenue) ** (1.0 / years) - 1.0
