"""Guard financial ratios against negative or missing denominators."""

from __future__ import annotations

import pytest

from backend.analytics.ratios.debt_to_equity import DebtToEquityCalculator
from backend.analytics.ratios.leverage import CroicCalculator, PbCalculator
from backend.analytics.ratios.roe import RoeCalculator
from backend.analytics.ratios.roic import IncrementalRoicCalculator, RoicCalculator
from backend.domain.value_objects.financials_normalized import NormalizedFinancials
from backend.intelligence.quality_metrics import compute_quality_metrics


def _row(**overrides) -> NormalizedFinancials:
    values = {
        "ticker": "T",
        "fiscal_year": 2025,
        "net_income": -100.0,
        "ebit": -50.0,
        "total_debt": 100.0,
        "stockholders_equity": -500.0,
        "total_assets": 1_000.0,
        "total_liabilities": 1_500.0,
        "cash_and_equivalents": 0.0,
        "free_cash_flow": 50.0,
    }
    values.update(overrides)
    return NormalizedFinancials(**values)


def test_negative_equity_does_not_produce_attractive_ratios():
    assert RoeCalculator().calculate(net_income=-100.0, equity=-500.0) is None
    assert DebtToEquityCalculator().calculate(total_debt=100.0, equity=-500.0) is None
    assert PbCalculator().calculate(market_cap=1_000.0, equity=-500.0) is None

    metrics = compute_quality_metrics([_row()])
    assert metrics["roe_mean"] is None
    assert metrics["debt_to_equity"] is None


def test_roic_requires_reported_debt_and_positive_invested_capital():
    calculator = RoicCalculator()

    assert (
        calculator.calculate(
            ebit=-50.0,
            total_debt=100.0,
            equity=-300.0,
            cash=0.0,
        )
        is None
    )
    assert (
        calculator.calculate(
            ebit=100.0,
            total_debt=None,
            equity=500.0,
            cash=0.0,
        )
        is None
    )
    assert (
        calculator.calculate(
            ebit=100.0,
            total_debt=100.0,
            equity=100.0,
            cash=250.0,
        )
        is None
    )
    assert calculator.calculate(
        ebit=100.0,
        total_debt=100.0,
        equity=500.0,
        cash=100.0,
    ) == pytest.approx(79.0 / 500.0)


def test_incremental_roic_rejects_negative_equity_and_nonpositive_delta_capital():
    calculator = IncrementalRoicCalculator()

    assert (
        calculator.calculate(
            ebit_current=200.0,
            ebit_prior=100.0,
            debt_current=100.0,
            debt_prior=100.0,
            equity_current=-100.0,
            equity_prior=500.0,
            cash_current=0.0,
            cash_prior=0.0,
        )
        is None
    )
    assert (
        calculator.calculate(
            ebit_current=200.0,
            ebit_prior=100.0,
            debt_current=100.0,
            debt_prior=100.0,
            equity_current=500.0,
            equity_prior=600.0,
            cash_current=0.0,
            cash_prior=0.0,
        )
        is None
    )


def test_croic_requires_positive_invested_capital():
    calculator = CroicCalculator()
    assert calculator.calculate(free_cash_flow=100.0, invested_capital=-50.0) is None
    assert calculator.calculate(free_cash_flow=100.0, invested_capital=0.0) is None
    assert calculator.calculate(free_cash_flow=100.0, invested_capital=500.0) == 0.2
