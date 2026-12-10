"""Unit tests for the deep backtest runner (pure math and snapshot plumbing)."""

from __future__ import annotations

import json
import random
from datetime import date

import pytest

from scripts.deep_backtest import (
    Config,
    PriceBook,
    analyze_regime,
    as_of,
    bootstrap_cagr_ci,
    cagr,
    compute_capture,
    compute_metrics,
    max_drawdown,
    p_value_two_sided,
    random_paths,
    regime_analysis,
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

    result = run_benchmark("SPY", config, book, "index", min_years=1)

    assert result is not None
    assert result.annual_returns == [pytest.approx(0.10)]
    assert result.type == "index"


def test_compute_capture_ratios():
    returns = [0.20, 0.10, -0.10]
    spy = [0.10, 0.05, -0.20]

    up, down = compute_capture(returns, spy)

    assert up == pytest.approx(2.0)
    assert down == pytest.approx(0.5)


def test_analyze_regime_filters_by_year():
    returns = [0.10, 0.20, -0.05]
    years = [2015, 2016, 2017]
    spy = [0.05, 0.10, -0.10]

    cell = analyze_regime(returns, years, spy, 2016, 2017)

    assert cell["cagr"] == pytest.approx((1.20 * 0.95) ** 0.5 - 1.0)
    assert cell["upside_capture"] == pytest.approx(0.20 / 0.10)
    assert cell["downside_capture"] == pytest.approx(-0.05 / -0.10)


def test_regime_analysis_builds_every_regime():
    years = list(range(2015, 2025))
    spy = [0.10] * len(years)
    method = [0.12] * len(years)
    dataset = {
        "strategies": [
            {
                "name": "SPY",
                "type": "index",
                "years": years,
                "annual_returns": spy,
                "metrics": {},
            },
            {
                "name": "graham",
                "type": "methodology",
                "years": years,
                "annual_returns": method,
                "metrics": {},
            },
        ],
        "random": {"random-20": {"paths": [[0.08] * len(years)] * 3}},
        "config": {},
    }

    payload = regime_analysis(dataset)

    assert len(payload["regimes"]) == 9
    assert payload["strategies"]["graham"]["regimes"]["2020"]["cagr"] == pytest.approx(
        0.12
    )
    assert (
        payload["strategies"]["graham"]["regimes"]["2020"]["t_stat_vs_random20"] is None
    )
    assert payload["strategies"]["graham"]["upside_capture"] == pytest.approx(1.2)


def test_partial_benchmark_needs_the_minimum_years():
    config = Config(start_year=2009, end_year=2014)
    snapshot = {
        "QUAL": {
            **{as_of(year).isoformat(): 100.0 for year in range(2013, 2015)},
            as_of(2015).isoformat(): 110.0,
        }
    }
    book = PriceBook(snapshot=snapshot)

    assert run_benchmark("QUAL", config, book, "index") is None
    result = run_benchmark("QUAL", config, book, "index", min_years=2)
    assert result is not None
    assert result.years == [2013, 2014]
