"""Unit tests for the deep backtest runner (pure math and snapshot plumbing)."""

from __future__ import annotations

import json
import random
from datetime import date

import pytest

from scripts.deep_backtest import (
    Config,
    PriceBook,
    as_of,
    bootstrap_cagr_ci,
    cagr,
    compute_metrics,
    max_drawdown,
    p_value_two_sided,
    random_paths,
    run_benchmark,
    run_methodology,
)


def test_cagr_compounds_annual_returns():
    assert cagr([0.10, 0.10]) == pytest.approx(0.10)
    assert cagr([0.5, -0.5]) == pytest.approx(0.75**0.5 - 1.0)


def test_max_drawdown_uses_peak_to_trough():
    assert max_drawdown([0.5, -0.5]) == pytest.approx(-0.5)
    assert max_drawdown([0.1, 0.1]) == pytest.approx(0.0)


def test_compute_metrics_reports_alpha_beta_and_hit_rate():
    returns = [0.10, -0.05, 0.20, 0.05]
    spy = [0.05, -0.02, 0.10, 0.02]

    metrics = compute_metrics(returns, spy)

    assert metrics["cagr"] == pytest.approx(cagr(returns))
    assert metrics["hit_rate"] == pytest.approx(0.75)
    assert metrics["best_year"] == pytest.approx(0.20)
    assert metrics["worst_year"] == pytest.approx(-0.05)
    assert metrics["beta"] is not None and metrics["beta"] > 1
    assert metrics["alpha_vs_spy"] is not None
    assert metrics["max_drawdown"] <= 0


def test_bootstrap_interval_contains_the_point_estimate():
    returns = [0.12, -0.03, 0.18, 0.04, 0.09, -0.01, 0.15, 0.02, 0.07, 0.11]

    low, high = bootstrap_cagr_ci(returns, rounds=500, seed=42)

    assert low <= cagr(returns) <= high


def test_p_value_is_small_for_large_t_stats():
    assert p_value_two_sided(0.0) == pytest.approx(1.0)
    assert p_value_two_sided(2.0) < 0.05


def test_price_book_snapshot_only_never_fetches():
    book = PriceBook(snapshot={"A": {"2024-12-31": 10.0}})

    assert book.get("A", date(2024, 12, 31)) == 10.0
    assert book.get("A", date(2025, 12, 31)) is None
    assert book.get("B", date(2024, 12, 31)) is None


def test_price_book_roundtrips_a_snapshot(tmp_path):
    book = PriceBook(snapshot={"A": {"2024-12-31": 10.0}})
    path = tmp_path / "snapshot.json"

    book.save(path)
    loaded = json.loads(path.read_text(encoding="utf-8"))

    assert loaded == {"A": {"2024-12-31": 10.0}}


class _Repo:
    def get_sp500_universe(self, as_of):
        return ["A", "B", "C", "D", "E", "F"]


def _book() -> PriceBook:
    prices = {}
    for index, ticker in enumerate("ABCDEF"):
        for year in range(2015, 2026):
            prices.setdefault(ticker, {})[as_of(year).isoformat()] = (
                100.0 + index + year
            )
    return PriceBook(snapshot=prices)


def test_random_paths_are_reproducible_with_the_same_seed():
    config = Config(start_year=2015, end_year=2016)

    first = random_paths(_Repo(), config, _book(), 2, False, random.Random(42), paths=5)
    second = random_paths(
        _Repo(), config, _book(), 2, False, random.Random(42), paths=5
    )

    assert first == second
    assert len(first) == 5
    assert len(first[0]) == 2


def test_random_tiers_never_leverage():
    config = Config(start_year=2015, end_year=2016)

    paths = random_paths(_Repo(), config, _book(), 5, True, random.Random(7), paths=3)

    assert len(paths) == 3
    assert all(len(path) == 2 for path in paths)


def test_missing_prices_yield_a_flat_random_year():
    config = Config(start_year=2015, end_year=2015)
    empty = PriceBook(snapshot={})

    paths = random_paths(_Repo(), config, empty, 2, False, random.Random(1), paths=2)

    assert paths == [[0.0], [0.0]]


class _FakeService:
    def run(self, tickers, name, **kwargs):
        from types import SimpleNamespace

        return SimpleNamespace(
            per_year=[
                SimpleNamespace(year=2023, complete=True, portfolio_return=0.10),
                SimpleNamespace(year=2024, complete=True, portfolio_return=0.05),
            ],
            snapshot_out={"A": {as_of(2023).isoformat(): 100.0}},
            evaluated=12,
            signals={"BUY": 3},
            pit_coverage=0.9,
            survivorship_bias=True,
        )


def test_run_methodology_extracts_complete_years():
    book = PriceBook(snapshot={})
    config = Config(start_year=2023, end_year=2024)

    result = run_methodology(_FakeService(), "graham", config, book, {})

    assert result is not None
    assert result.years == [2023, 2024]
    assert result.annual_returns == [0.10, 0.05]
    assert result.extra["evaluated"] == 12
    assert book.get("A", as_of(2023)) == 100.0


def test_run_benchmark_returns_none_when_a_price_is_missing():
    config = Config(start_year=2023, end_year=2023)
    book = PriceBook(snapshot={"SPY": {as_of(2023).isoformat(): 100.0}})

    assert run_benchmark("SPY", config, book, "index") is None


def test_run_benchmark_computes_compound_returns():
    config = Config(start_year=2023, end_year=2023)
    book = PriceBook(
        snapshot={
            "SPY": {
                as_of(2023).isoformat(): 100.0,
                as_of(2024).isoformat(): 110.0,
            }
        }
    )

    result = run_benchmark("SPY", config, book, "index")

    assert result is not None
    assert result.annual_returns == [pytest.approx(0.10)]
    assert result.type == "index"
