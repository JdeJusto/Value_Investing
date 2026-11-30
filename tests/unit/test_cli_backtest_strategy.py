"""Strategy-mode CLI backtest price alignment and validation."""

from __future__ import annotations

from argparse import Namespace

import pytest

from cli.commands import backtest


def _args(**overrides) -> Namespace:
    values = {
        "methodology": None,
        "prices": "prices.csv",
        "top": 1,
        "rebalance": "1",
        "tickers": ["AAPL"],
        "years": 3,
        "strategy": "buffett",
        "json": True,
    }
    values.update(overrides)
    return Namespace(**values)


def test_strategy_backtest_requires_real_price_file():
    with pytest.raises(SystemExit, match="requires --prices"):
        backtest._run(_args(prices=None))


def test_strategy_prices_measure_forward_year_after_snapshot(monkeypatch, capsys):
    snapshots = [
        {
            "year": 2020,
            "analyses": {"AAPL": {"score": 1}},
            "prices": {},
        }
    ]
    captured = {}
    monkeypatch.setattr(backtest, "build_universe", lambda _tickers: ["AAPL"])
    monkeypatch.setattr(
        backtest,
        "_load_prices",
        lambda _path: {"AAPL": {2019: 90.0, 2020: 100.0, 2021: 110.0}},
    )
    monkeypatch.setattr(
        backtest, "_build_snapshots", lambda _tickers, _years: {2020: snapshots[0]}
    )
    monkeypatch.setattr(backtest, "get_strategy", lambda _name: lambda *_args: ["AAPL"])

    def capture_run_backtest(actual_snapshots, *_args, **_kwargs):
        captured["prices"] = actual_snapshots[0]["prices"]["AAPL"]
        return {"periods": 1, "cagr": 0.1}

    monkeypatch.setattr(backtest, "run_backtest", capture_run_backtest)

    backtest._run(_args())

    assert captured["prices"] == (100.0, 110.0)
    assert '"periods": 1' in capsys.readouterr().out


def test_strategy_backtest_rejects_nonoverlapping_price_file(monkeypatch):
    monkeypatch.setattr(backtest, "build_universe", lambda _tickers: ["AAPL"])
    monkeypatch.setattr(
        backtest,
        "_load_prices",
        lambda _path: {"AAPL": {2018: 80.0, 2019: 90.0}},
    )
    monkeypatch.setattr(
        backtest,
        "_build_snapshots",
        lambda _tickers, _years: {
            2020: {"year": 2020, "analyses": {"AAPL": {}}, "prices": {}}
        },
    )

    with pytest.raises(SystemExit, match="no complete price pairs"):
        backtest._run(_args())
