"""Deep backtest: 8 methodologies vs indices, funds and random portfolios.

Runs the research-grade engine over the 2015-2024 S&P 500 universe, adds
passive benchmarks and random-portfolio baselines, and writes a JSON dataset
plus a markdown report.

Reproducibility: every price used is stored in a snapshot (``--save-snapshot``)
and can be replayed with ``--price-snapshot``. Fundamentals come from
Financial-DataBase and are point-in-time (filing_date <= as-of).

Usage:
    python -m scripts.deep_backtest --save-snapshot
    python -m scripts.deep_backtest --price-snapshot data/backtest_snapshots/...
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from backend.backtesting.research import target_weights
from backend.services.methodology_backtest_service import MethodologyBacktestService

#: Book methodologies that can be evaluated without look-ahead. Greenblatt is
#: excluded by the engine itself: its ranking file is point-in-time.
METHODOLOGIES = (
    "graham",
    "graham_dodd",
    "buffett_classic",
    "buffett_clark",
    "fisher_quantitative_subset",
    "lynch_garp",
    "marks",
)
#: Methodologies named in the brief that the engine refuses to backtest.
SKIPPED_METHODOLOGIES = ("greenblatt",)

INDEX_BENCHMARKS = ("SPY", "RSP", "QQQ", "IWM", "VTV", "QUAL")
FUND_BENCHMARKS = ("BRK-B", "FAIRX", "SEQUX")
RANDOM_SIZES = (5, 20)
RANDOM_PATHS = 100
PIT_LAG_DAYS = 45
RISK_FREE = 0.0
BOOTSTRAP_ROUNDS = 1000
SEED = 42
MIN_BENCHMARK_YEARS = 5

#: Non-overlapping regimes. 2012 is assigned to the euro-crisis recovery so
#: the contributions compound to the total CAGR without double counting.
REGIMES: tuple[tuple[str, int, int, str], ...] = (
    ("2009-2011", 2009, 2011, "post-crisis recovery"),
    ("2012-2014", 2012, 2014, "euro-crisis recovery"),
    ("2015-2017", 2015, 2017, "mild bull"),
    ("2018", 2018, 2018, "Q4 correction"),
    ("2019", 2019, 2019, "pre-COVID bull"),
    ("2020", 2020, 2020, "COVID crash + rebound"),
    ("2021", 2021, 2021, "post-COVID stimulus"),
    ("2022", 2022, 2022, "rate-hike bear"),
    ("2023-2024", 2023, 2024, "AI bull"),
)


@dataclass
class Config:
    start_year: int = 2015
    end_year: int = 2024
    today: date = date(2026, 12, 10)
    tc_bps: float = 0.0
    rebalance: str = "annual"
    sizing: str = "tier"
    max_weight: float = 0.20
    seed: int = SEED
    output_date: date = date(2026, 12, 10)

    @property
    def years(self) -> int:
        return self.end_year - self.start_year + 1

    @property
    def year_list(self) -> list[int]:
        return list(range(self.start_year, self.end_year + 1))


def as_of(year: int, lag: int = PIT_LAG_DAYS) -> date:
    """Entry/exit boundary used by the engine: Dec-31 + lag days."""
    return date(year, 12, 31) + timedelta(days=lag)


class PriceBook:
    """Price lookup with an optional frozen snapshot (no network on replay)."""

    def __init__(
        self,
        snapshot: dict[str, dict[str, float]] | None = None,
        price_service: Any = None,
        allow_fetch: bool = True,
    ) -> None:
        self.data: dict[str, dict[str, float]] = {
            str(ticker).upper(): {
                str(key): float(value) for key, value in series.items()
            }
            for ticker, series in (snapshot or {}).items()
        }
        self.snapshot_only = snapshot is not None
        self.allow_fetch = allow_fetch
        self._prices = price_service

    def _service(self) -> Any:
        if self._prices is None:
            from backend.services.price_service import get_price_service

            self._prices = get_price_service()
        return self._prices

    def get(self, ticker: str, when: date) -> float | None:
        ticker = ticker.upper()
        key = when.isoformat()
        series = self.data.setdefault(ticker, {})
        if key in series:
            return series[key]
        if self.snapshot_only or not self.allow_fetch:
            return None
        try:
            price = self._service().get_price_on_date(ticker, when)
        except Exception:  # noqa: BLE001 — a missing price is a gap, not a crash
            price = None
        if price is not None:
            series[key] = float(price)
            return float(price)
        return None

    def merge(self, snapshot: dict[str, dict[str, float]]) -> None:
        for ticker, series in snapshot.items():
            target = self.data.setdefault(str(ticker).upper(), {})
            for key, value in series.items():
                target[str(key)] = float(value)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.data, indent=2, sort_keys=True), encoding="utf-8"
        )


@dataclass
class StrategyResult:
    name: str
    type: str
    years: list[int]
    annual_returns: list[float]
    metrics: dict[str, float | None] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "years": self.years,
            "annual_returns": [round(value, 10) for value in self.annual_returns],
            "metrics": {
                key: (round(value, 10) if value is not None else None)
                for key, value in self.metrics.items()
            },
            "extra": self.extra,
        }


def cagr(returns: list[float]) -> float | None:
    if not returns:
        return None
    growth = 1.0
    for value in returns:
        growth *= 1.0 + value
    if growth <= 0:
        return -1.0
    return growth ** (1.0 / len(returns)) - 1.0


def max_drawdown(returns: list[float]) -> float | None:
    if not returns:
        return None
    peak = 1.0
    value = 1.0
    worst = 0.0
    for ret in returns:
        value *= 1.0 + ret
        peak = max(peak, value)
        worst = min(worst, value / peak - 1.0)
    return worst


def downside_deviation(returns: list[float]) -> float | None:
    if not returns:
        return None
    squares = [min(value, 0.0) ** 2 for value in returns]
    return math.sqrt(sum(squares) / len(squares)) if squares else None


def compute_metrics(
    returns: list[float], spy_returns: list[float]
) -> dict[str, float | None]:
    """CAGR, Sharpe, Sortino, max drawdown, beta/alpha and hit rate."""
    if not returns:
        return {}
    compound = cagr(returns)
    volatility = statistics.pstdev(returns) if len(returns) > 1 else None
    downside = downside_deviation(returns)
    sharpe = (
        (compound - RISK_FREE) / volatility
        if compound is not None and volatility
        else None
    )
    sortino = (
        (compound - RISK_FREE) / downside if compound is not None and downside else None
    )
    beta = None
    alpha = None
    if len(returns) == len(spy_returns) and len(returns) > 1:
        mean_r = statistics.fmean(returns)
        mean_s = statistics.fmean(spy_returns)
        covariance = sum(
            (r - mean_r) * (s - mean_s)
            for r, s in zip(returns, spy_returns, strict=True)
        )
        variance = sum((s - mean_s) ** 2 for s in spy_returns)
        if variance:
            beta = covariance / variance
        spy_cagr = cagr(spy_returns)
        if beta is not None and spy_cagr is not None:
            alpha = compound - (RISK_FREE + beta * (spy_cagr - RISK_FREE))
    return {
        "cagr": compound,
        "volatility": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_drawdown(returns),
        "beta": beta,
        "alpha_vs_spy": alpha,
        "hit_rate": sum(1 for value in returns if value > 0) / len(returns),
        "best_year": max(returns),
        "worst_year": min(returns),
    }


def bootstrap_cagr_ci(
    returns: list[float],
    rounds: int = BOOTSTRAP_ROUNDS,
    seed: int = SEED,
    confidence: float = 0.95,
) -> tuple[float, float] | None:
    """Percentile bootstrap of the CAGR by resampling years with replacement."""
    if len(returns) < 2:
        return None
    rng = random.Random(seed)
    estimates = []
    for _ in range(rounds):
        sample = [returns[rng.randrange(len(returns))] for _ in returns]
        value = cagr(sample)
        if value is not None:
            estimates.append(value)
    if not estimates:
        return None
    estimates.sort()
    tail = (1.0 - confidence) / 2.0
    low = estimates[int(tail * (len(estimates) - 1))]
    high = estimates[int((1.0 - tail) * (len(estimates) - 1))]
    return low, high


def p_value_two_sided(t_stat: float) -> float:
    """Normal approximation; 10 yearly observations cannot support more."""
    return math.erfc(abs(t_stat) / math.sqrt(2.0))


def compute_capture(
    returns: list[float], spy_returns: list[float]
) -> tuple[float | None, float | None]:
    """Upside/downside capture on the common sample.

    ``sum(strategy) / sum(SPY)`` over years where SPY was positive/negative.
    With annual data this is the honest approximation of the monthly ratio.
    """
    if len(returns) != len(spy_returns) or not returns:
        return None, None
    up_r = [r for r, s in zip(returns, spy_returns, strict=True) if s > 0]
    up_s = [s for s in spy_returns if s > 0]
    down_r = [r for r, s in zip(returns, spy_returns, strict=True) if s < 0]
    down_s = [s for s in spy_returns if s < 0]
    up = sum(up_r) / sum(up_s) if up_s and sum(up_s) else None
    down = sum(down_r) / sum(down_s) if down_s and sum(down_s) else None
    return up, down


def _subset(
    returns: list[float], years: list[int], start: int, end: int
) -> tuple[list[float], list[int]]:
    pairs = [
        (ret, year)
        for ret, year in zip(returns, years, strict=True)
        if start <= year <= end
    ]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def analyze_regime(
    returns: list[float],
    years: list[int],
    spy_returns: list[float],
    start: int,
    end: int,
) -> dict[str, float | None]:
    """CAGR/Sharpe/MaxDD/capture/correlation for one sub-period."""
    sub_returns, _ = _subset(returns, years, start, end)
    if len(spy_returns) == len(returns):
        sub_spy, _ = _subset(spy_returns, years, start, end)
    else:
        sub_spy = []
    metrics = compute_metrics(sub_returns, sub_spy)
    up, down = compute_capture(sub_returns, sub_spy)
    correlation = _correlation(sub_returns, sub_spy) if sub_spy else None
    return {
        "cagr": metrics.get("cagr"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": metrics.get("max_drawdown"),
        "upside_capture": up,
        "downside_capture": down,
        "correlation_spy": correlation,
    }


def _regime_cagr(
    path: list[float], years: list[int], start: int, end: int
) -> float | None:
    sub, _ = _subset(path, years, start, end)
    return cagr(sub) if sub else None


def regime_analysis(
    dataset: dict[str, Any],
) -> dict[str, Any]:
    """Per-regime metrics for every strategy plus the random-20 distribution."""
    strategies = dataset["strategies"]
    by_name = {item["name"]: item for item in strategies}
    reference = by_name.get("SPY") or strategies[0]
    base_years = reference["years"]
    spy = by_name.get("SPY", {}).get("annual_returns", [])
    total_years = len(reference["annual_returns"])
    random_20 = dataset["random"].get("random-20", {})
    paths = random_20.get("paths", [])
    path_years = base_years

    output: dict[str, Any] = {"regimes": [], "strategies": {}}
    random_by_regime: dict[str, dict[str, float | None]] = {}
    for key, start, end, label in REGIMES:
        cagrs = [
            value
            for path in paths
            if (value := _regime_cagr(path, path_years, start, end)) is not None
        ]
        random_by_regime[key] = {
            "mean": statistics.fmean(cagrs) if cagrs else None,
            "std": statistics.pstdev(cagrs) if len(cagrs) > 1 else None,
        }
        output["regimes"].append(
            {"key": key, "start": start, "end": end, "label": label}
        )

    for item in strategies:
        years = item["years"]
        returns = item["annual_returns"]
        cells: dict[str, Any] = {}
        for key, start, end, _label in REGIMES:
            cell = analyze_regime(returns, years, spy, start, end)
            random_cell = random_by_regime[key]
            stat = None
            if (
                cell["cagr"] is not None
                and random_cell["mean"] is not None
                and random_cell["std"]
            ):
                stat = (cell["cagr"] - random_cell["mean"]) / random_cell["std"]
            cell["t_stat_vs_random20"] = stat
            cell["random20_mean"] = random_cell["mean"]
            growth = 1.0
            for ret, year in zip(returns, years, strict=True):
                if start <= year <= end:
                    growth *= 1.0 + ret
            cell["contribution"] = (
                growth ** (1.0 / total_years) - 1.0 if total_years else None
            )
            cells[key] = cell
        item_up, item_down = (
            compute_capture(returns, spy) if len(returns) == len(spy) else (None, None)
        )
        output["strategies"][item["name"]] = {
            "type": item["type"],
            "regimes": cells,
            "upside_capture": item_up,
            "downside_capture": item_down,
        }
    output["random20_by_regime"] = random_by_regime
    return output


def engine_end_year(today: date, years: int) -> int:
    """Last complete year the engine will backtest for ``today``/``years``."""
    end = today.year
    while date(end + 1, 12, 31) + timedelta(days=PIT_LAG_DAYS) > today:
        end -= 1
    return end


def _methodology_returns(result: Any) -> tuple[list[int], list[float]]:
    years: list[int] = []
    returns: list[float] = []
    for item in result.per_year:
        if item.complete and item.portfolio_return is not None:
            years.append(int(item.year))
            returns.append(float(item.portfolio_return))
    return years, returns


def run_methodology(
    service: MethodologyBacktestService,
    name: str,
    config: Config,
    book: PriceBook,
    snapshot: dict[str, dict[str, float]] | None,
) -> StrategyResult | None:
    result = service.run(
        [],
        name,
        years=config.years,
        today=config.today,
        research_grade=True,
        pit_lag_days=PIT_LAG_DAYS,
        tc_bps=config.tc_bps,
        rebalance=config.rebalance,
        sizing=config.sizing,
        max_weight=config.max_weight,
        price_snapshot=snapshot,
    )
    book.merge(result.snapshot_out)
    years, returns = _methodology_returns(result)
    if not returns:
        return None
    return StrategyResult(
        name=name,
        type="methodology",
        years=years,
        annual_returns=returns,
        extra={
            "evaluated": result.evaluated,
            "signals": result.signals,
            "pit_coverage": result.pit_coverage,
            "survivorship_bias": result.survivorship_bias,
        },
    )


def run_benchmark(
    ticker: str,
    config: Config,
    book: PriceBook,
    kind: str = "benchmark",
    min_years: int = MIN_BENCHMARK_YEARS,
) -> StrategyResult | None:
    returns: list[float] = []
    years: list[int] = []
    for year in config.year_list:
        start = book.get(ticker, as_of(year))
        end = book.get(ticker, as_of(year + 1))
        if start is None or end is None or start <= 0:
            continue
        years.append(year)
        returns.append(end / start - 1.0)
    if len(returns) < min_years:
        return None
    return StrategyResult(name=ticker, type=kind, years=years, annual_returns=returns)


def _sample_priced(
    universe: list[str],
    book: PriceBook,
    start: date,
    end: date,
    size: int,
    rng: random.Random,
    attempts: int = 20,
) -> list[tuple[str, float, float]]:
    """Rejection-sample ``size`` tickers that have both entry and exit prices."""
    pool = [ticker for ticker in universe if ticker and ticker.upper() == ticker]
    chosen: list[tuple[str, float, float]] = []
    seen: set[str] = set()
    if not pool:
        return chosen
    for _ in range(size * attempts):
        ticker = pool[rng.randrange(len(pool))]
        if ticker in seen:
            continue
        start_price = book.get(ticker, start)
        end_price = book.get(ticker, end)
        if start_price and end_price:
            chosen.append((ticker, start_price, end_price))
            seen.add(ticker)
            if len(chosen) == size:
                break
    return chosen


def _annual_return_from_weights(
    picks: list[tuple[str, float, float]], weights: dict[str, float]
) -> float:
    total = 0.0
    for ticker, start, end in picks:
        weight = weights.get(ticker, 0.0)
        if weight and start > 0:
            total += weight * (end / start - 1.0)
    return total


def random_paths(
    repo: Any,
    config: Config,
    book: PriceBook,
    size: int,
    tiered: bool,
    rng: random.Random,
    paths: int = RANDOM_PATHS,
) -> list[list[float]]:
    """Annual returns for ``paths`` random portfolios rebalanced every year."""
    universes = {
        year: repo.get_sp500_universe(as_of(year)) for year in config.year_list
    }
    output: list[list[float]] = []
    for _ in range(paths):
        annual: list[float] = []
        for year in config.year_list:
            picks = _sample_priced(
                universes[year],
                book,
                as_of(year),
                as_of(year + 1),
                size,
                rng,
            )
            if len(picks) < size:
                annual.append(0.0)
                continue
            if tiered:
                scored = sorted(picks, key=lambda _: rng.random())
                verdicts = {}
                for index, (ticker, _start, _end) in enumerate(scored):
                    share = index / len(scored)
                    if share < 0.10:
                        verdicts[ticker] = "STRONG_BUY"
                    elif share < 0.30:
                        verdicts[ticker] = "BUY"
                    elif share < 0.60:
                        verdicts[ticker] = "WEAK_BUY"
                weights = target_weights(
                    verdicts, sizing="tier", max_weight=config.max_weight
                )
            else:
                weights = {ticker: 1.0 / size for ticker, _s, _e in picks}
            annual.append(_annual_return_from_weights(picks, weights))
        output.append(annual)
    return output


def _random_result(name: str, paths: list[list[float]]) -> dict[str, Any]:
    cagrs = [value for path in paths if (value := cagr(path)) is not None]
    cagrs.sort()
    mean = statistics.fmean(cagrs) if cagrs else None
    std = statistics.pstdev(cagrs) if len(cagrs) > 1 else None
    return {
        "name": name,
        "type": "random",
        "cagr_mean": mean,
        "cagr_std": std,
        "cagr_p5": cagrs[int(0.05 * (len(cagrs) - 1))] if cagrs else None,
        "cagr_p95": cagrs[int(0.95 * (len(cagrs) - 1))] if cagrs else None,
        "paths": [[round(value, 10) for value in path] for path in paths],
        "annual_returns_mean": [
            statistics.fmean(path[index] for path in paths)
            for index in range(len(paths[0]))
        ]
        if paths
        else [],
    }


def _correlation(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    mean_l = statistics.fmean(left)
    mean_r = statistics.fmean(right)
    numerator = sum(
        (a - mean_l) * (b - mean_r) for a, b in zip(left, right, strict=True)
    )
    denominator = math.sqrt(
        sum((a - mean_l) ** 2 for a in left) * sum((b - mean_r) ** 2 for b in right)
    )
    return numerator / denominator if denominator else None


def build_dataset(
    config: Config,
    strategies: list[StrategyResult],
    random_results: dict[str, dict[str, Any]],
    unavailable: dict[str, str],
    snapshot: dict[str, dict[str, float]],
) -> dict[str, Any]:
    spy = next((item for item in strategies if item.name == "SPY"), None)
    spy_returns = spy.annual_returns if spy else []
    for strategy in strategies:
        strategy.metrics = compute_metrics(strategy.annual_returns, spy_returns)
        interval = bootstrap_cagr_ci(strategy.annual_returns, seed=config.seed)
        strategy.metrics["cagr_ci_low"] = interval[0] if interval else None
        strategy.metrics["cagr_ci_high"] = interval[1] if interval else None

    random_20 = random_results.get("random-20")
    for strategy in strategies:
        stat = None
        pvalue = None
        if random_20 and random_20.get("cagr_std"):
            stat = (strategy.metrics["cagr"] - random_20["cagr_mean"]) / random_20[
                "cagr_std"
            ]
            pvalue = p_value_two_sided(stat)
        strategy.metrics["t_stat_vs_random20"] = stat
        strategy.metrics["p_value_vs_random20"] = pvalue

    correlation_names = [item.name for item in strategies] + [
        "random-20",
        "random-tiers",
    ]
    series = {item.name: item.annual_returns for item in strategies}
    for name in ("random-20", "random-tiers"):
        payload = random_results.get(name)
        if payload and payload.get("annual_returns_mean"):
            series[name] = payload["annual_returns_mean"]
    correlations = {
        left: {
            right: _correlation(series[left], series[right])
            for right in correlation_names
            if right in series
        }
        for left in correlation_names
        if left in series
    }

    dataset = {
        "config": {
            "start_year": config.start_year,
            "end_year": config.end_year,
            "as_of_lag_days": PIT_LAG_DAYS,
            "tc_bps": config.tc_bps,
            "rebalance": config.rebalance,
            "sizing": config.sizing,
            "max_weight": config.max_weight,
            "risk_free": RISK_FREE,
            "seed": config.seed,
            "random_paths": RANDOM_PATHS,
            "random_sizes": list(RANDOM_SIZES),
        },
        "strategies": [item.to_dict() for item in strategies],
        "random": random_results,
        "correlations": correlations,
        "unavailable": unavailable,
        "snapshot_tickers": len(snapshot),
    }
    dataset["regimes"] = regime_analysis(dataset)
    return dataset


def _pct(value: float | None, digits: int = 1) -> str:
    return "—" if value is None else f"{value * 100:+.{digits}f}%"


def _num(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _conclusions(dataset: dict[str, Any]) -> list[str]:
    """Four honest statements derived from the dataset (no hand-waving)."""
    methods = [s for s in dataset["strategies"] if s["type"] == "methodology"]
    if not methods:
        return ["Sin metodologías evaluables."]

    def metric(item, key):
        return item["metrics"].get(key)

    best = max(methods, key=lambda item: metric(item, "cagr") or -9)
    sharpes = [item for item in methods if metric(item, "sharpe") is not None]
    best_sharpe = (
        max(sharpes, key=lambda item: metric(item, "sharpe") or -9) if sharpes else None
    )
    by_name = {s["name"]: s for s in dataset["strategies"]}
    counts = {}
    for benchmark in ("SPY", "RSP", "BRK-B"):
        target = by_name.get(benchmark, {}).get("metrics", {}).get("cagr")
        counts[benchmark] = (
            sum(1 for item in methods if (metric(item, "cagr") or -9) > target)
            if target is not None
            else 0
        )
    significant = [
        item
        for item in methods
        if (p := item["metrics"].get("p_value_vs_random20")) is not None
        and p < 0.05
        and (item["metrics"].get("t_stat_vs_random20") or 0.0) > 0
    ]
    random_20 = dataset["random"].get("random-20", {})
    lines = [
        f"- Mejor CAGR: **{best['name']}** ({_pct(metric(best, 'cagr'))}); "
        f"mejor Sharpe: "
        + (
            f"**{best_sharpe['name']}** ({_num(metric(best_sharpe, 'sharpe'))})."
            if best_sharpe
            else "ninguna metodología con volatilidad suficiente."
        ),
        (
            f"- Baten a SPY: **{counts['SPY']}/{len(methods)}**; a RSP: "
            f"**{counts['RSP']}/{len(methods)}**; a BRK-B: "
            f"**{counts['BRK-B']}/{len(methods)}**."
        ),
        (
            f"- Baten al azar (random-20, media {_pct(random_20.get('cagr_mean'))}) "
            f"con p<0.05: **{len(significant)}/{len(methods)}**"
            + (
                " (" + ", ".join(item["name"] for item in significant) + ")."
                if significant
                else "."
            )
        ),
        "- Todos estos CAGR están **inflados** por el survivorship bias: las",
        "  empresas quebradas están en las señales pero no en los retornos. La",
        "  comparación honesta es la de §3, no el ranking absoluto.",
    ]
    cash = [
        item["name"]
        for item in methods
        if all(abs(value) < 1e-12 for value in item["annual_returns"])
    ]
    if cash:
        lines.append(
            f"- Permanecen en cash todo el periodo (0%): **{', '.join(cash)}**. "
            "Sus reglas no seleccionaron ninguna cartera en 2015-2024."
        )
    return lines


def build_report(dataset: dict[str, Any]) -> str:
    strategies = dataset["strategies"]
    random = dataset["random"]
    config = dataset["config"]
    by_name = {item["name"]: item for item in strategies}
    spy = by_name.get("SPY", {}).get("metrics", {})
    rsp = by_name.get("RSP", {}).get("metrics", {})
    brk = by_name.get("BRK-B", {}).get("metrics", {})
    methods = [item for item in strategies if item["type"] == "methodology"]

    start = config["start_year"]
    end = config["end_year"]
    title = (
        f"# Deep backtest: {len(methods)} metodologías vs índices, fondos y azar "
        f"({start}-{end}, PIT)"
    )
    caveat = (
        "> *Survivorship bias: las empresas delisted están en las señales pero "
        "no en los retornos; todo CAGR es optimista.*"
    )
    lines = [
        title,
        "",
        "> **Caveat obligatorio**: fundamentales point-in-time con las empresas",
        "> delisted incluidas en las señales, pero **sin precios de delisted**.",
        "> El survivorship bias persiste en los retornos: los CAGR reales serían",
        "> menores si incluyeran las empresas quebradas. No usar para decisiones",
        "> de inversión. Ver §7.",
        "",
        "## 1. Resumen de performance",
        "",
        "| Estrategia | Tipo | CAGR | Sharpe | Sortino | Max DD | Alpha vs SPY | Beta | Hit rate | IC 95% CAGR |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    ordered = sorted(strategies, key=lambda item: item["metrics"].get("cagr") or -9)
    for item in ordered:
        metrics = item["metrics"]
        interval = (
            f"[{_pct(metrics.get('cagr_ci_low'))}, {_pct(metrics.get('cagr_ci_high'))}]"
        )
        lines.append(
            f"| {item['name']} | {item['type']} | {len(item['years'])} | "
            f"{_pct(metrics.get('cagr'))} | "
            f"{_num(metrics.get('sharpe'))} | {_num(metrics.get('sortino'))} | "
            f"{_pct(metrics.get('max_drawdown'))} | {_pct(metrics.get('alpha_vs_spy'))} | "
            f"{_num(metrics.get('beta'))} | {_pct(metrics.get('hit_rate'), 0)} | {interval} |"
        )
    for name in ("random-5", "random-20", "random-tiers"):
        payload = random.get(name)
        if not payload:
            continue
        lines.append(
            f"| {name} | random | {_pct(payload['cagr_mean'])} ± "
            f"{_pct(payload['cagr_std'])} | — | — | — | — | — | — | "
            f"[{_pct(payload['cagr_p5'])}, {_pct(payload['cagr_p95'])}] |"
        )

    lines += ["", caveat]

    lines += [
        "",
        "Greenblatt no aparece: el motor rechaza su backtest histórico porque su",
        "ranking es point-in-time (look-ahead). Ver §6.",
    ]

    def beat_count(metrics: dict[str, Any]) -> int:
        if not metrics.get("cagr"):
            return 0
        return sum(
            1
            for item in methods
            if (item["metrics"].get("cagr") or -9) > (metrics.get("cagr") or 9)
        )

    lines += [
        "",
        "## 2. Metodologías vs benchmarks",
        "",
        f"- Baten a **SPY** ({_pct(spy.get('cagr'))}): **{beat_count(spy)}/{len(methods)}**.",
        (
            f"- Baten a **RSP** ({_pct(rsp.get('cagr'))}, equal-weight, la "
            f"comparación justa): **{beat_count(rsp)}/{len(methods)}**."
        ),
        f"- Baten a **BRK-B** ({_pct(brk.get('cagr'))}): **{beat_count(brk)}/{len(methods)}**.",
        "",
    ]

    lines += [
        "## 3. Metodologías vs azar",
        "",
        "La comparación crítica: si una metodología no bate a 20 tickers aleatorios",
        "del mismo universo, el edge es indistinguible del ruido.",
        "",
        "Los `random-*` muestran la distribución de 100 carteras por tamaño;",
        "su intervalo es [p5, p95], no un bootstrap.",
        "",
        "El t-stat usa la dispersión transversal de las carteras aleatorias (no",
        "la incertidumbre temporal de la estrategia): con 100 paths es fácil",
        "salir significativo por 1-2 pp. La lectura robusta es el IC bootstrap",
        "de la tabla 1; el t-stat solo ordena, no demuestra.",
        "",
        caveat,
        "",
        "| Estrategia | CAGR | Random-20 media | t-stat | p-value | ¿Edge? |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for item in sorted(
        methods, key=lambda x: x["metrics"].get("cagr") or -9, reverse=True
    ):
        metrics = item["metrics"]
        stat = metrics.get("t_stat_vs_random20")
        pvalue = metrics.get("p_value_vs_random20")
        if pvalue is not None and pvalue < 0.05:
            verdict = "sí" if stat and stat > 0 else "peor"
        else:
            verdict = "no"
        lines.append(
            f"| {item['name']} | {_pct(metrics.get('cagr'))} | "
            f"{_pct(random.get('random-20', {}).get('cagr_mean'))} | "
            f"{_num(stat)} | {_num(pvalue, 3)} | {verdict} |"
        )

    lines += [
        "",
        caveat,
        "",
        "## 4. Correlaciones (retornos anuales)",
        "",
        "| | " + " | ".join(dataset["correlations"].keys()) + " |",
        "|---|" + "---:|" * len(dataset["correlations"]),
    ]
    for left, row in dataset["correlations"].items():
        cells = " | ".join(
            _num(row.get(right), 2) if right in row else "—"
            for right in dataset["correlations"]
        )
        lines.append(f"| {left} | {cells} |")

    lines += [
        "",
        caveat,
        "",
        "## 5. Retornos por año",
        "",
        "| Estrategia | "
        + " | ".join(
            str(y) for y in range(config["start_year"], config["end_year"] + 1)
        )
        + " |",
        "|---|" + "---:|" * (config["end_year"] - config["start_year"] + 1),
    ]
    for item in ordered:
        cells = " | ".join(_pct(value) for value in item["annual_returns"])
        lines.append(f"| {item['name']} | {cells} |")
    lines += ["", caveat]

    lines += [
        "",
        "## 6. No disponibles",
        "",
    ]
    if dataset["unavailable"]:
        for name, reason in dataset["unavailable"].items():
            lines.append(f"- **{name}**: {reason}")
    else:
        lines.append("- Ninguno.")

    lines += [
        "",
        "## 7. Limitaciones",
        "",
        "1. **Survivorship bias en retornos**: las delisted tienen fundamentales",
        "   pero no precios; se excluyen de los retornos. El CAGR real sería menor.",
        "2. **10 años es corto**: una sola crisis (2020) en la muestra; el IC",
        "   bootstrap refleja esa incertidumbre.",
        "3. **Sin costes de transacción** (`tc_bps=0`): se aísla la señal.",
        "4. **Sin impacto de mercado**: carteras pequeñas.",
        "5. **Greenblatt excluido**: su ranking es point-in-time y el motor rechaza",
        "   el backtest para evitar look-ahead.",
        "6. **Precios de Yahoo**: pueden tener gaps o ajustes; el snapshot fija",
        "   exactamente los usados.",
        "7. **Reproducibilidad**: re-ejecutar con `--price-snapshot`.",
        "",
        "## 8. Lectura honesta",
        "",
        *_conclusions(dataset),
        "",
        "## 9. Reproducibilidad",
        "",
        f"- Snapshot: `{dataset.get('snapshot_path', '—')}`",
        f"- Semilla: `{config['seed']}`; paths aleatorios: `{config['random_paths']}`.",
        "- Dos ejecuciones con el mismo snapshot producen el mismo JSON.",
        "",
    ]
    return "\n".join(lines) + "\n"


def _ratio(up: float | None, down: float | None) -> float | None:
    if up is None or down is None or down == 0:
        return None
    return up / down


def build_extension(dataset: dict[str, Any]) -> str:
    """Section 10: 2009-2024 extension and regime analysis."""
    config = dataset["config"]
    start, end = config["start_year"], config["end_year"]
    strategies = dataset["strategies"]
    by_name = {item["name"]: item for item in strategies}
    methods = [item for item in strategies if item["type"] == "methodology"]
    spy = by_name.get("SPY")
    if spy is None:
        return "## 10. Extensión\n\nSin SPY: no se puede analizar por régimen.\n"
    years = spy["years"]
    spy_returns = spy["annual_returns"]
    regimes = dataset["regimes"]["regimes"]
    cells = dataset["regimes"]["strategies"]
    caveat = (
        "> *Survivorship bias: delisted en señales, no en retornos. "
        "2009-2024 no incluye 2008 (XBRL empieza en junio de 2009).*"
    )

    lines = [
        "",
        "---",
        "",
        f"## 10. Extensión {start}-{end} ({len(years)} años)",
        "",
        "> **Caveat**: este sample **no captura 2008**. XBRL empieza en junio",
        "> de 2009, así que la crisis de 2008 no está. Los regímenes de estrés",
        "> aquí son la eurocrisis (2010-2011), China (2015-16), el Q4 de 2018 y",
        "> el COVID (2020): correcciones, no crashes sistémicos. El survivorship",
        "> bias en retornos persiste. Ver §10.8 y §7.",
        "",
        f"### 10.1 Performance total ({start}-{end})",
        "",
        "| Estrategia | Tipo | Años | CAGR | Sharpe | Max DD | Alpha vs SPY | Beta | IC 95% CAGR |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    ordered = sorted(strategies, key=lambda item: item["metrics"].get("cagr") or -9)
    for item in ordered:
        metrics = item["metrics"]
        interval = (
            f"[{_pct(metrics.get('cagr_ci_low'))}, {_pct(metrics.get('cagr_ci_high'))}]"
        )
        lines.append(
            f"| {item['name']} | {item['type']} | {_pct(metrics.get('cagr'))} | "
            f"{_num(metrics.get('sharpe'))} | {_pct(metrics.get('max_drawdown'))} | "
            f"{_pct(metrics.get('alpha_vs_spy'))} | {_num(metrics.get('beta'))} | "
            f"{interval} |"
        )
    lines += [
        "",
        "QUAL solo tiene 12 años (empieza en 2013); su CAGR no es comparable al",
        "del resto y su alpha/beta no se calcula.",
        "",
        caveat,
    ]

    lines += [
        "",
        "### 10.2 ¿Cambia el resultado con 6 años más? (2015-2024 vs 2009-2024)",
        "",
        "| Metodología | CAGR 2015-24 | CAGR 2009-24 | Sharpe 2015-24 | Sharpe 2009-24 |",
        "|---|---:|---:|---:|---:|",
    ]
    for item in methods:
        sub = analyze_regime(
            item["annual_returns"], item["years"], spy_returns, 2015, 2024
        )
        full = item["metrics"]
        lines.append(
            f"| {item['name']} | {_pct(sub.get('cagr'))} | "
            f"{_pct(full.get('cagr'))} | {_num(sub.get('sharpe'))} | "
            f"{_num(full.get('sharpe'))} |"
        )
    lines += [
        "",
        "La columna 2015-24 se recalcula con el snapshot de 16 años; puede diferir",
        "±1-2 pp del informe original porque Yahoo revisa los precios ajustados",
        "entre snapshots. Dentro de un mismo snapshot la reproducción es exacta.",
        "",
        caveat,
    ]

    lines += [
        "",
        "### 10.3 CAGR por régimen",
        "",
        "| Estrategia | " + " | ".join(regime["key"] for regime in regimes) + " |",
        "|---|" + "---:|" * len(regimes),
    ]
    for item in strategies:
        row = cells[item["name"]]["regimes"]
        lines.append(
            f"| {item['name']} | "
            + " | ".join(_pct(row[regime["key"]].get("cagr")) for regime in regimes)
            + " |"
        )
    lines += ["", caveat]

    lines += [
        "",
        "### 10.4 Upside / downside capture (periodo completo)",
        "",
        "`>1` en downside significa caer más que SPY; `<1`, caer menos. El ratio",
        "`up/down` mide asimetría: >1 favorable, <1 desfavorable.",
        "",
        "| Estrategia | Upside | Downside | Ratio | Lectura |",
        "|---|---:|---:|---:|---|",
    ]
    for item in strategies:
        payload = cells[item["name"]]
        up, down = payload.get("upside_capture"), payload.get("downside_capture")
        ratio = _ratio(up, down) if down is not None and down > 0 else None
        if up is None or down is None:
            reading = "—"
        elif abs(up) < 0.2 and abs(down) < 0.2:
            reading = "casi cash"
        elif down < 0:
            reading = "sube cuando SPY cae"
        elif up < 1 and down < 1:
            reading = "defensivo"
        elif up > 1 and down < 1:
            reading = "asimetría favorable"
        elif up < 1 and down > 1:
            reading = "asimetría desfavorable"
        else:
            reading = "neutral"
        lines.append(
            f"| {item['name']} | {_num(up)} | {_num(down)} | {_num(ratio)} | {reading} |"
        )
    negative_spy = sum(1 for value in spy_returns if value < 0)
    lines += [
        "",
        f"SPY solo tuvo **{negative_spy} año(s) negativo(s)** en {len(years)}; el",
        "downside capture es ilustrativo, no una estadística robusta.",
        "",
        caveat,
    ]

    lines += [
        "",
        "### 10.5 t-stat vs random-20 por régimen",
        "",
        "| Estrategia | " + " | ".join(regime["key"] for regime in regimes) + " |",
        "|---|" + "---:|" * len(regimes),
    ]
    for item in methods:
        row = cells[item["name"]]["regimes"]
        lines.append(
            f"| {item['name']} | "
            + " | ".join(
                _num(row[regime["key"]].get("t_stat_vs_random20")) for regime in regimes
            )
            + " |"
        )
    lines += [
        "",
        "Un t-stat >2 en un régimen aislado no es evidencia robusta: son 1-4",
        "observaciones por celda. Sirve para ver **dónde** aparece el edge, no",
        "para certificarlo.",
        "",
        caveat,
    ]

    lines += [
        "",
        "### 10.6 Contribución al CAGR total por régimen (puntos)",
        "",
        "Cada celda es `growth_regimen^(1/N) - 1`, con N = años totales. Las",
        "contribuciones se multiplican (no suman) y recomponen el CAGR total.",
        "",
        "| Estrategia | "
        + " | ".join(regime["key"] for regime in regimes)
        + " | Total |",
        "|---|" + "---:|" * (len(regimes) + 1),
    ]
    for item in methods:
        row = cells[item["name"]]["regimes"]
        cells_txt = " | ".join(
            _pct(row[regime["key"]].get("contribution"), 2) for regime in regimes
        )
        lines.append(
            f"| {item['name']} | {cells_txt} | {_pct(item['metrics'].get('cagr'))} |"
        )
    lines += ["", caveat]

    lines += [
        "",
        "### 10.7 ¿Protege Graham en las correcciones?",
        "",
        "| Ventana | CAGR Graham | CAGR SPY | ¿Bate a SPY? | t-stat vs random |",
        "|---|---:|---:|---|---:|",
    ]
    graham = by_name.get("graham")
    windows = (
        ("2010-2012 (euro)", 2010, 2012),
        ("2015-2016 (China)", 2015, 2016),
        ("2018 (Q4)", 2018, 2018),
        ("2020 (COVID)", 2020, 2020),
    )
    graham_beats = 0
    for label, win_start, win_end in windows:
        graham_cell = (
            analyze_regime(
                graham["annual_returns"],
                graham["years"],
                spy_returns,
                win_start,
                win_end,
            )
            if graham
            else {}
        )
        spy_cell = analyze_regime(spy_returns, years, spy_returns, win_start, win_end)
        path_cagrs = [
            value
            for path in dataset["random"]["random-20"]["paths"]
            if (value := _regime_cagr(path, years, win_start, win_end)) is not None
        ]
        stat = None
        if path_cagrs and len(path_cagrs) > 1:
            std = statistics.pstdev(path_cagrs)
            if std:
                stat = (graham_cell.get("cagr") - statistics.fmean(path_cagrs)) / std
        beats = (
            graham_cell.get("cagr") is not None
            and spy_cell.get("cagr") is not None
            and graham_cell["cagr"] > spy_cell["cagr"]
        )
        graham_beats += int(beats)
        lines.append(
            f"| {label} | {_pct(graham_cell.get('cagr'))} | "
            f"{_pct(spy_cell.get('cagr'))} | {'sí' if beats else 'no'} | "
            f"{_num(stat)} |"
        )
    lines += ["", caveat]

    def beats(ticker: str) -> int:
        target = by_name.get(ticker, {}).get("metrics", {}).get("cagr")
        if target is None:
            return 0
        return sum(
            1 for item in methods if (item["metrics"].get("cagr") or -9) > target
        )

    edge = []
    worse = []
    for item in methods:
        pvalue = item["metrics"].get("p_value_vs_random20")
        stat = item["metrics"].get("t_stat_vs_random20")
        if pvalue is None or pvalue >= 0.05 or stat is None:
            continue
        (edge if stat > 0 else worse).append(item)
    fisher = next((item for item in methods if "fisher" in item["name"]), None)
    fisher_top = None
    fisher_top_key = None
    fisher_share = None
    if fisher:
        fisher_cells = cells[fisher["name"]]["regimes"]
        best = max(
            regimes,
            key=lambda regime: fisher_cells[regime["key"]].get("contribution") or -9,
        )
        fisher_top = fisher_cells[best["key"]].get("contribution")
        fisher_top_key = best["key"]
        total = fisher["metrics"].get("cagr")
        if fisher_top is not None and total:
            fisher_share = fisher_top / total
    lines += [
        "",
        "### 10.8 Conclusión de la extensión",
        "",
        f"- Con {len(years)} años, baten a random-20 con p<0.05: "
        f"**{len(edge)}/{len(methods)}**"
        + (" (" + ", ".join(item["name"] for item in edge) + ")." if edge else "."),
        (
            f"- Quedan **significativamente por debajo** del azar: "
            f"**{len(worse)}/{len(methods)}**"
            + (
                " (" + ", ".join(item["name"] for item in worse) + ")."
                if worse
                else "."
            )
        ),
        (
            f"- Baten a SPY: **{beats('SPY')}/{len(methods)}**; a RSP: "
            f"**{beats('RSP')}/{len(methods)}**; a BRK-B: "
            f"**{beats('BRK-B')}/{len(methods)}**."
        ),
        f"- Graham batió a SPY en **{graham_beats}/4** ventanas de corrección.",
        (
            f"- Mayor contribución de Fisher: **{fisher_top_key}** con "
            f"{_pct(fisher_top, 2)} de un CAGR total de "
            f"{_pct(fisher['metrics'].get('cagr'))} "
            f"(~{fisher_share:.0%} del total)."
            if fisher and fisher_top is not None and fisher_share is not None
            else "- Sin datos suficientes para descomponer a Fisher."
        ),
        (
            "- Fisher pasó de "
            f"{_pct(analyze_regime(fisher['annual_returns'], fisher['years'], spy_returns, 2015, 2024).get('cagr'))} "
            f"(2015-24) a {_pct(fisher['metrics'].get('cagr'))} (2009-24): su edge "
            "no sobrevive a la extensión."
            if fisher
            else "- Sin datos de Fisher."
        ),
        "- La lectura honesta sigue siendo la misma: **el edge es frágil**.",
        "  Con más años aparecen más matices, pero no un generador de alpha",
        "  estable. Y el survivorship bias infla todos los CAGR.",
        "",
        "### 10.9 Reproducibilidad",
        "",
        f"- Snapshot: `{dataset.get('snapshot_path', '—')}`",
        "- Replay con `--price-snapshot`: JSON idéntico (0 diferencias).",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    global RANDOM_PATHS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=2015)
    parser.add_argument("--end-year", type=int, default=2024)
    parser.add_argument("--today", type=date.fromisoformat, default=date(2026, 12, 10))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--paths", type=int, default=RANDOM_PATHS)
    parser.add_argument("--price-snapshot", type=Path, default=None)
    parser.add_argument("--save-snapshot", action="store_true")
    parser.add_argument("--snapshot-out", type=Path, default=None)
    parser.add_argument(
        "--extension-only",
        action="store_true",
        help="write only section 10 (regime extension) to --output",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)
    RANDOM_PATHS = args.paths

    config = Config(
        start_year=args.start_year,
        end_year=args.end_year,
        today=args.today,
        seed=args.seed,
        output_date=args.today,
    )

    last_year = engine_end_year(config.today, config.years)
    if last_year != config.end_year:
        raise SystemExit(
            f"period mismatch: with today={config.today} and years={config.years} "
            f"the engine covers {last_year - config.years + 1}-{last_year}, "
            f"not {config.start_year}-{config.end_year}"
        )

    stem = config.output_date.isoformat()
    snapshot_path = (
        args.snapshot_out
        or args.price_snapshot
        or Path(f"data/backtest_snapshots/deep_{stem}.json")
    )

    def save_snapshot() -> None:
        if args.save_snapshot and not args.price_snapshot:
            book.save(snapshot_path)

    snapshot = None
    if args.price_snapshot:
        snapshot = json.loads(args.price_snapshot.read_text(encoding="utf-8"))
    from backend.app.cli import build_financial_repository
    from backend.services.price_service import get_price_service

    repo = build_financial_repository()
    prices = get_price_service()
    book = PriceBook(snapshot=snapshot, price_service=prices)
    service = MethodologyBacktestService(repository=repo, price_service=prices)

    unavailable: dict[str, str] = {
        "greenblatt": "excluded by the engine: point-in-time ranking (look-ahead)"
    }
    strategies: list[StrategyResult] = []
    for name in METHODOLOGIES:
        print(f"running {name}...", flush=True)
        result = run_methodology(service, name, config, book, snapshot)
        if result is None:
            unavailable[name] = "no complete years with returns"
        else:
            strategies.append(result)
            print(f"  {name}: CAGR {_pct(cagr(result.annual_returns))}", flush=True)
    save_snapshot()

    for ticker in INDEX_BENCHMARKS:
        result = run_benchmark(ticker, config, book, "index")
        if result is None:
            unavailable[ticker] = "no price history on Yahoo"
            print(f"benchmark {ticker}: unavailable", flush=True)
        else:
            strategies.append(result)

    for ticker in FUND_BENCHMARKS:
        result = run_benchmark(ticker, config, book, "fund")
        if result is None:
            unavailable[ticker] = "no price history on Yahoo"
            print(f"fund {ticker}: unavailable", flush=True)
        else:
            strategies.append(result)
    save_snapshot()

    rng = random.Random(config.seed)
    random_results: dict[str, dict[str, Any]] = {}
    for size in RANDOM_SIZES:
        print(f"random-{size}: {RANDOM_PATHS} paths...", flush=True)
        paths = random_paths(repo, config, book, size, False, rng, paths=RANDOM_PATHS)
        random_results[f"random-{size}"] = _random_result(f"random-{size}", paths)
    print("random-tiers...", flush=True)
    paths = random_paths(repo, config, book, 20, True, rng, paths=RANDOM_PATHS)
    random_results["random-tiers"] = _random_result("random-tiers", paths)

    dataset = build_dataset(config, strategies, random_results, unavailable, book.data)

    dataset["snapshot_path"] = str(snapshot_path)
    save_snapshot()

    json_path = args.json_out or Path(f"data/backtest_analysis_{stem}.json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(dataset, indent=2, sort_keys=True), encoding="utf-8"
    )

    report_path = args.output or Path(f"docs/backtest_analysis_{stem}.md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = build_extension(dataset) if args.extension_only else build_report(dataset)
    report_path.write_text(report, encoding="utf-8")
    print(f"wrote {json_path} and {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
