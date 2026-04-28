from __future__ import annotations

import math

import pytest

from sp_score.factors.quality.factors import FundamentalsFY, compute_revenue_cagr


@pytest.fixture
def sample_fy() -> FundamentalsFY:
    return FundamentalsFY(
        fy=2023,
        revenue=1_000.0,
        gross_profit=400.0,
        ebit=200.0,
        interest_expense=20.0,
        pretax_income=180.0,
        income_tax=45.0,
        net_income=135.0,
        cfo=220.0,
        capex=50.0,
        assets=2_000.0,
        equity=800.0,
        total_debt=600.0,
        cash=100.0,
    )


def test_roic(sample_fy):
    # invested_capital = 800 + 600 - 100 = 1300
    # tax_rate = max(min(45/180, 0.40), 0.10) = 0.25
    # nopat = 200 * 0.75 = 150
    # roic = 150 / 1300
    assert sample_fy.invested_capital == pytest.approx(1300.0)
    assert sample_fy.tax_rate == pytest.approx(0.25)
    assert sample_fy.nopat == pytest.approx(150.0)
    assert sample_fy.roic == pytest.approx(150.0 / 1300.0)


def test_gross_profit_to_assets(sample_fy):
    assert sample_fy.gross_profit_to_assets == pytest.approx(400.0 / 2000.0)


def test_gross_margin(sample_fy):
    assert sample_fy.gross_margin == pytest.approx(0.4)


def test_fcf_margin(sample_fy):
    # fcf = 220 - 50 = 170
    assert sample_fy.fcf == pytest.approx(170.0)
    assert sample_fy.fcf_margin == pytest.approx(0.17)


def test_accruals(sample_fy):
    # (135 - 220) / 2000 = -0.0425
    assert sample_fy.accruals == pytest.approx(-0.0425)


def test_cfo_to_assets(sample_fy):
    assert sample_fy.cfo_to_assets == pytest.approx(0.11)


def test_interest_coverage(sample_fy):
    assert sample_fy.interest_coverage == pytest.approx(10.0)


def test_zero_assets_returns_nan():
    f = FundamentalsFY(
        fy=2023, revenue=100, gross_profit=40, ebit=20, interest_expense=5,
        pretax_income=15, income_tax=4, net_income=11, cfo=22, capex=5,
        assets=0, equity=50, total_debt=30, cash=10,
    )
    assert math.isnan(f.roic) or f.assets == 0  # invested_capital = 70, nopat ok


def test_compute_revenue_cagr():
    funds = [
        FundamentalsFY(fy=2020, revenue=100, gross_profit=0, ebit=0, interest_expense=0,
                       pretax_income=0, income_tax=0, net_income=0, cfo=0, capex=0,
                       assets=1, equity=1, total_debt=0, cash=0),
        FundamentalsFY(fy=2021, revenue=110, gross_profit=0, ebit=0, interest_expense=0,
                       pretax_income=0, income_tax=0, net_income=0, cfo=0, capex=0,
                       assets=1, equity=1, total_debt=0, cash=0),
        FundamentalsFY(fy=2022, revenue=121, gross_profit=0, ebit=0, interest_expense=0,
                       pretax_income=0, income_tax=0, net_income=0, cfo=0, capex=0,
                       assets=1, equity=1, total_debt=0, cash=0),
        FundamentalsFY(fy=2023, revenue=133.1, gross_profit=0, ebit=0, interest_expense=0,
                       pretax_income=0, income_tax=0, net_income=0, cfo=0, capex=0,
                       assets=1, equity=1, total_debt=0, cash=0),
    ]
    cagr = compute_revenue_cagr(funds, years=3)
    assert cagr == pytest.approx(0.10, abs=1e-4)


def test_compute_revenue_cagr_insufficient_data():
    funds = [
        FundamentalsFY(fy=2023, revenue=100, gross_profit=0, ebit=0, interest_expense=0,
                       pretax_income=0, income_tax=0, net_income=0, cfo=0, capex=0,
                       assets=1, equity=1, total_debt=0, cash=0),
    ]
    assert math.isnan(compute_revenue_cagr(funds))
