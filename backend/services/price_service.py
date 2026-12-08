"""Real-time price service.

Fetches current and historical prices from Yahoo Finance on demand using
yfinance. Prices are NEVER persisted to any database — every request hits
the network (or a short-lived in-memory cache, default 15 minutes).

This service is the single entry point for price data in the algorithmic
layer of Value Investing. Fundamentals keep living in Financial-DataBase;
prices live here, in real time.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast


class _LazyModuleProxy:
    """Lazy module attribute proxy.

    ``yf`` keeps working as ``yf.Ticker(...)`` (and stays patchable by the
    tests as ``backend.services.price_service.yf.Ticker``) while the actual
    yfinance import — which pulls in numpy/pandas, ~0.5s — only happens on
    first attribute access, so importing this service never pays it.
    """

    def __init__(self, module_name: str) -> None:
        self._yf_module_name = module_name

    def __getattr__(self, attr: str):
        import importlib

        mod = importlib.import_module(self._yf_module_name)
        value = getattr(mod, attr)
        object.__setattr__(self, attr, value)
        return value


yf = _LazyModuleProxy("yfinance")

logger = logging.getLogger("backend.price_service")
# yfinance logs "Crumb fetch rate-limited (HTTP 429)" at WARNING. The retry
# below handles it; keep the output clean unless debugging is requested.
if os.getenv("PRICE_YF_VERBOSE", "").lower() not in ("1", "true", "yes"):
    logging.getLogger("yfinance").setLevel(logging.ERROR)

DEFAULT_CACHE_TTL_SECONDS = 900  # 15 minutes
# Maximum number of yfinance requests per minute to avoid rate limiting
MAX_REQUESTS_PER_MINUTE = 60
# Minimum delay between batches of requests (seconds)
MIN_BATCH_DELAY = 1.0

# --- yfinance retry / pacing / on-disk cache -------------------------------
#: Minimum gap between two yfinance calls (seconds). Override in tests with
#: ``PRICE_MIN_INTERVAL=0`` so the suite does not sleep.
MIN_REQUEST_INTERVAL = float(os.getenv("PRICE_MIN_INTERVAL", "1.0"))
#: Attempts per yfinance call (exponential backoff + jitter on 429/transient).
RETRY_ATTEMPTS = max(1, int(os.getenv("PRICE_RETRY_ATTEMPTS", "3")))
#: Local disk cache for historical prices (a cache, not a database).
DISK_CACHE_DIR = Path(os.getenv("PRICE_DISK_CACHE_DIR", "data/price_cache"))
DISK_CACHE_ENABLED = os.getenv("PRICE_DISK_CACHE", "1").lower() not in (
    "0",
    "false",
    "no",
)
#: A range ending within this many days is re-fetched after one day.
DISK_CACHE_RECENT_DAYS = 7
DISK_CACHE_RECENT_TTL_SECONDS = 24 * 60 * 60
#: Message used by refresh/backtest when Yahoo rate-limits persistently.
RATE_LIMIT_REASON = "Yahoo rate-limited (429). Retry later or cache."

_request_lock = threading.Lock()
_last_request_at = 0.0


def _throttle() -> None:
    """Space yfinance calls by at least MIN_REQUEST_INTERVAL seconds."""
    global _last_request_at
    interval = float(MIN_REQUEST_INTERVAL)
    if interval <= 0:
        return
    with _request_lock:
        elapsed = time.monotonic() - _last_request_at
        if elapsed < interval:
            time.sleep(interval - elapsed)
        _last_request_at = time.monotonic()


def _yf_call(fetcher: Callable[[], object], *, description: str = "yfinance"):
    """Call ``fetcher`` with throttling, retries and exponential backoff.

    Retries every failure except an explicit 401/unauthorized session (which
    retrying cannot fix). 429 is retried a bounded number of times with
    jitter; after the last attempt the exception propagates so callers can
    report the rate-limit reason.
    """
    last_exc: BaseException | None = None
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        _throttle()
        try:
            return fetcher()
        except Exception as exc:
            last_exc = exc
            _non_transient, status, _reason = classify_fetch_exception(exc)
            if status == 401:
                raise
            if attempt == RETRY_ATTEMPTS:
                raise
            delay = (
                0.0
                if MIN_REQUEST_INTERVAL <= 0
                else (2 ** (attempt - 1)) + random.uniform(0.0, 0.5)
            )
            logger.debug(
                "%s failed (attempt %d/%d): %s; retrying in %.1fs",
                description,
                attempt,
                RETRY_ATTEMPTS,
                exc,
                delay,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def _disk_cache_path(
    ticker: str, start_date: date | None, end_date: date | None
) -> Path:
    """Deterministic cache path that never embeds the raw ticker.

    The ticker is user-controlled (CLI/API), so it must not reach a filesystem
    path: a value like ``../../etc/passwd`` would escape the cache directory.
    Hashing it keeps the name deterministic and collision-resistant without
    carrying the tainted string into the path (CodeQL py/path-injection).
    """
    normalized = str(ticker).strip().upper()
    if not normalized:
        raise ValueError("empty ticker")
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]
    start = start_date.isoformat() if start_date else "full"
    end = end_date.isoformat() if end_date else "now"
    return DISK_CACHE_DIR / f"{digest}_{start}_{end}.json"


def _disk_cache_get(
    ticker: str, start_date: date | None, end_date: date | None
) -> list[tuple[date, float]] | None:
    if not DISK_CACHE_ENABLED:
        return None
    try:
        path = _disk_cache_path(ticker, start_date, end_date)
        if not path.exists():
            return None
        recent = end_date is None or end_date >= datetime.now(UTC).date() - timedelta(
            days=DISK_CACHE_RECENT_DAYS
        )
        if recent:
            age = time.time() - path.stat().st_mtime
            if age > DISK_CACHE_RECENT_TTL_SECONDS:
                return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [(date.fromisoformat(day), float(close)) for day, close in payload]
    except (OSError, ValueError, TypeError):
        return None


def _disk_cache_set(
    ticker: str,
    start_date: date | None,
    end_date: date | None,
    prices: list[tuple[date, float]],
) -> None:
    if not DISK_CACHE_ENABLED or not prices:
        return
    try:
        DISK_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = _disk_cache_path(ticker, start_date, end_date)
        path.write_text(
            json.dumps([[day.isoformat(), close] for day, close in prices]),
            encoding="utf-8",
        )
    except (OSError, ValueError):
        logger.debug("Could not write the price cache for %s", ticker, exc_info=True)


# Categories for a failed price/quote fetch (see classify_price_failure).
PRICE_FAILURE_DELISTED = "delisted"
PRICE_FAILURE_GLITCH = "yahoo_glitch"
PRICE_FAILURE_MAPPING = "mapping"
PRICE_FAILURE_UNKNOWN = "unknown"
# Not a classification: tickers never attempted because the Yahoo preflight
# proved the provider unreachable. Counted separately so a rate limit is never
# reported as thousands of individual data failures.
PRICE_FAILURE_NO_YAHOO = "no_yahoo"

# Failure classes that retries cannot fix. A 429 means "come back later" and a
# 401 means the session/crumb is unusable; both are answered the same way
# forever, and retrying them is how one refusal becomes a throttle. Measured
# cost of getting this wrong: 2 528 tickers x 3 attempts x (1 s + 2 s) of
# backoff ~= 30 minutes of sleeping for a failure that was never transient.
NON_TRANSIENT_STATUSES = (401, 429)
ABORT_REASON_429 = "yahoo_429"
ABORT_REASON_401 = "yahoo_401"
ABORT_REASON_OTHER = "yahoo_unavailable"


def classify_fetch_exception(exc: BaseException) -> tuple[bool, int | None, str]:
    """Classify one failed yfinance call: (non_transient, http_status, reason).

    Non-transient means "stop asking": 429 (rate limit) and 401 (invalid
    crumb / unauthorized session) are permanent for the current run. Everything
    else — 5xx, timeouts, DNS, empty frames — is transient and keeps the normal
    retry policy.
    """
    type_name = type(exc).__name__.lower()
    text = str(exc)
    lowered = text.lower()
    if "ratelimit" in type_name or "too many requests" in lowered or "429" in text:
        return True, 429, "rate limited (429)"
    if "invalid crumb" in lowered or "401" in text or "unauthorized" in lowered:
        return True, 401, "unauthorized session / invalid crumb (401)"
    for status in NON_TRANSIENT_STATUSES:
        if f"HTTP {status}" in text or f"http {status}" in lowered:
            return True, status, f"HTTP {status}"
    return False, None, f"{type(exc).__name__}: {text}"


class PriceStageAbort(Exception):
    """Raised to stop the whole price stage on a non-transient provider failure.

    Carries the machine-readable reason so the run state and the report can say
    what happened (``yahoo_429`` / ``yahoo_401``) instead of showing thousands
    of identical per-ticker failures.
    """

    def __init__(self, reason: str, detail: str, after: int = 0):
        super().__init__(f"{reason} after {after} tickers: {detail}")
        self.reason = reason
        self.detail = detail
        self.after = after


def _snapshot_price(snap: dict) -> float | None:
    """Extract the live price from a Yahoo .info dict, or None.

    ``regularMarketPrice`` is the current quote (identical to the latest
    ``period="1d"`` close for actively-traded names); ``currentPrice`` is the
    fallback used for some instruments. Prefers a positive number.
    """
    for key in ("regularMarketPrice", "currentPrice", "lastPrice"):
        value = snap.get(key)
        if value is not None and float(value) > 0:
            return float(value)
    return None


class _EmptyFrame(Exception):
    """Retryable empty history frame (transient Yahoo window)."""


class PriceService:
    """Fetch real-time prices from Yahoo Finance without persisting them.

    Uses a small in-memory cache (``_CACHE_TTL`` seconds) so a single run
    with repeated requests for the same ticker/range does not hammer Yahoo.
    The cache is process-local and memory-only — nothing is written to disk
    or any database.
    """

    def __init__(
        self,
        cache_ttl: int | None = None,
        metrics=None,
        health_fn=None,
        abort_after: int = 0,
    ) -> None:
        self._cache: dict[str, tuple[float, object]] = {}
        if cache_ttl is None:
            try:
                cache_ttl = int(
                    os.getenv("PRICE_CACHE_TTL", str(DEFAULT_CACHE_TTL_SECONDS))
                )
            except (TypeError, ValueError):
                cache_ttl = DEFAULT_CACHE_TTL_SECONDS
        self._cache_ttl = cache_ttl
        # Optional run telemetry (NetworkMetrics) and availability preflight
        # (backend/services/yahoo_health.py). Both are optional: without them
        # the service behaves exactly as before.
        self._metrics = metrics
        self._health_fn = health_fn
        # Last preflight outcome, so a caller (the daily workflow) can act on
        # it without triggering another probe.
        self._last_health = None
        # Consecutive non-transient failures (429/401) and the threshold that
        # turns them into a stage abort. 0 disables the abort.
        self.abort_after = max(0, int(abort_after or 0))
        self._abort_lock = threading.Lock()
        self._abort_reason: str | None = None
        self._abort_streak = 0
        self._stage_status: dict[str, object] = {
            "status": "ok",
            "aborted_reason": None,
            "aborted_after": 0,
        }
        # Last per-ticker failure, so refresh can say *why* a price is absent
        # (not just "unavailable"). Cleared on a successful fetch.
        self._last_error: dict[str, str] = {}

    def get_last_error(self, ticker: str) -> str | None:
        """Human-readable reason for the ticker's last failed price fetch."""
        return self._last_error.get(str(ticker).upper())

    def _info(self, ticker: str, *, retries: bool = True) -> dict:
        """``yf.Ticker(ticker).info``, cached per ticker for the TTL.

        The quote summary carries price, market cap, beta, enterprise value
        and shares in one request. Caching the whole dict means
        ``get_market_cap()``, ``get_beta()`` and ``get_enterprise_value()``
        share one network call instead of issuing three.

        ``_fetch_market_snapshot`` keeps its own 3-attempt loop (and treats a
        429 as a stage-abort signal), so it opts out to avoid 3x3 calls.
        """
        key = f"info:{str(ticker).upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return cached
        if not retries:
            info = yf.Ticker(ticker).info
        else:
            info = _yf_call(
                lambda: yf.Ticker(ticker).info, description=f"info {ticker}"
            )
        if isinstance(info, dict) and info:
            self._set_cached(key, info)
        return cast(dict, info)

    # ------------------------------------------------------------------
    # cache helpers
    # ------------------------------------------------------------------
    def _get_cached(self, key: str) -> Any:
        # The cache holds heterogeneous values (prices, snapshots, DataFrames);
        # each caller narrows/validates the value it expects.
        entry = self._cache.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if time.time() - stored_at < self._cache_ttl:
            return value
        del self._cache[key]
        return None

    def _set_cached(self, key: str, value) -> None:
        self._cache[key] = (time.time(), value)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def get_current_price(self, ticker: str) -> float | None:
        """Return the latest closing price for a ticker, or None on failure."""
        key = f"current:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        price = self._fetch_current_price(ticker)
        if price is not None:
            self._set_cached(key, price)
        return price

    def get_batch_prices(
        self,
        tickers: list[str],
        chunk_size: int = 100,
    ) -> dict[str, float | None]:
        """Current prices for many tickers in one Yahoo bulk download.

        Batch operations (rank, screener prefetch, consensus) must never send
        one request per ticker to FMP/Tiingo: their free tiers are 250/day and
        50/hour. This method uses ``yf.download`` (one request per chunk),
        reuses the in-memory cache, and only falls back to the per-ticker
        provider chain for names the batch *did* answer without a price.
        A global batch failure returns ``None`` for that chunk instead of
        triggering hundreds of fallback calls.
        """
        wanted = [str(ticker).upper() for ticker in tickers if ticker]
        result: dict[str, float | None] = {}
        missing: list[str] = []
        for ticker in wanted:
            cached = self._get_cached(f"current:{ticker}")
            if cached is not None:
                result[ticker] = float(cached)
            else:
                missing.append(ticker)

        fallback: list[str] = []
        size = max(1, int(chunk_size))
        for start in range(0, len(missing), size):
            chunk = missing[start : start + size]
            try:
                frame = _yf_call(
                    lambda chunk=chunk: yf.download(
                        chunk,
                        period="5d",
                        interval="1d",
                        progress=False,
                        threads=True,
                        auto_adjust=True,
                    ),
                    description=f"batch download ({len(chunk)} tickers)",
                )
            except Exception as exc:  # noqa: BLE001 — fail the chunk, not 500 calls
                logger.warning(
                    "Yahoo batch download failed for %d tickers: %s; "
                    "leaving prices empty instead of cascading per-ticker",
                    len(chunk),
                    exc,
                )
                for ticker in chunk:
                    result[ticker] = None
                continue

            parsed = self._parse_batch_closes(frame, chunk)
            for ticker, price in parsed.items():
                result[ticker] = price
                self._set_cached(f"current:{ticker}", price)
            fallback.extend(ticker for ticker in chunk if ticker not in parsed)

        for ticker in fallback:
            result[ticker] = self.get_current_price(ticker)
        return result

    @staticmethod
    def _parse_batch_closes(frame, tickers: list[str]) -> dict[str, float]:
        """Extract the last close per ticker from a ``yf.download`` frame."""
        if frame is None or getattr(frame, "empty", True):
            return {}
        close = None
        columns = getattr(frame, "columns", None)
        if columns is not None and "Close" in columns:
            close = frame["Close"]
        else:
            try:
                close = frame.xs("Close", axis=1, level=0)
            except Exception:  # noqa: BLE001 — unexpected batch shape
                return {}
        result: dict[str, float] = {}
        if hasattr(close, "columns"):
            for ticker in tickers:
                if ticker in close.columns:
                    series = close[ticker].dropna()
                    if not series.empty:
                        result[ticker] = float(series.iloc[-1])
        else:
            series = close.dropna()
            if len(tickers) == 1 and not series.empty:
                result[tickers[0]] = float(series.iloc[-1])
        return result

    def get_current_prices(
        self,
        tickers: list[str],
        batch_size: int = 25,
        delay: float = 0.5,
        workers: int = 1,
    ) -> dict[str, float | None]:
        """Batch current-price fetch with rate-limit pacing.

        Prices already in the in-memory cache are reused; the rest are
        fetched in batches of ``batch_size`` with a ``delay`` pause between
        batches so a large universe does not hammer Yahoo Finance. When
        ``workers`` > 1 the per-ticker fetches of each batch run concurrently
        in a bounded thread pool (the pause between batches still paces the
        requests). Nothing is persisted. Returns ``{TICKER: price-or-None}``.
        """
        prices: dict[str, float | None] = {}
        remaining = [t.upper() for t in tickers if t]
        request_count = 0
        while remaining:
            batch, remaining = remaining[:batch_size], remaining[batch_size:]
            if workers > 1:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for ticker, price in zip(
                        batch, pool.map(self.get_current_price, batch)
                    ):
                        prices[ticker] = price
            else:
                for ticker in batch:
                    prices[ticker] = self.get_current_price(ticker)
            request_count += len(batch)
            # Enforce rate limit: after ~60 requests, sleep 60s
            if request_count >= 60:
                logger.debug("Rate limit threshold reached, sleeping 60s")
                time.sleep(60)
                request_count = 0
            if remaining and delay > 0:
                time.sleep(delay)
        return prices

    def get_historical_prices(
        self,
        ticker: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[tuple[date, float]]:
        """Return ``(date, close_price)`` pairs for a ticker and date range.

        Order: in-memory cache, then the local disk cache
        (``data/price_cache/``), then Yahoo. Nothing is written to FDB; the
        disk cache is a gitignored local artifact and recent ranges expire
        after one day.
        """
        key = f"hist:{ticker.upper()}:{start_date}:{end_date}"
        cached = self._get_cached(key)
        if cached is not None:
            return list(cached)

        from_disk = _disk_cache_get(ticker, start_date, end_date)
        if from_disk is not None:
            self._set_cached(key, tuple(from_disk))
            return list(from_disk)

        prices = self._fetch_historical_prices(ticker, start_date, end_date)
        # Cache an immutable tuple so callers can't mutate the cached value.
        self._set_cached(key, tuple(prices))
        _disk_cache_set(ticker, start_date, end_date, prices)
        return prices

    def get_price_on_date(
        self,
        ticker: str,
        target_date: date,
        window_days: int = 15,
    ) -> float | None:
        """Return the closing price of the trading day closest to a date.

        Apple's fiscal year, for example, ends in late September rather than
        December. This helper finds the closest available trading day within
        ``window_days`` on either side of ``target_date``.
        """
        if isinstance(target_date, str):
            target_date = date.fromisoformat(target_date)

        # One full-history fetch per ticker (cached): the old per-window
        # fetch made historical-valuation pay one network round-trip per
        # fiscal year (~10 per company). The window filter below keeps the
        # exact same "closest trading day" semantics.
        prices = self.get_historical_prices(ticker, start_date=date(2000, 1, 1))
        if not prices:
            return None
        window = [
            price
            for price in prices
            if abs((price[0] - target_date).days) <= window_days
        ]
        if not window:
            return None
        _best_date, best_close = min(
            window, key=lambda p: abs((p[0] - target_date).days)
        )
        return best_close

    def get_price_at_fiscal_year_end(
        self,
        ticker: str,
        fiscal_year: int,
        fiscal_year_end_date: date | None = None,
    ) -> float | None:
        """Return the closing price closest to a company's fiscal year end.

        ``fiscal_year_end_date`` can be supplied by the caller when the exact
        end date is known (e.g. from Financial-DataBase fundamentals);
        otherwise it defaults to December 31 of the fiscal year.
        """
        if fiscal_year_end_date is None:
            fiscal_year_end_date = date(fiscal_year, 12, 31)
        elif isinstance(fiscal_year_end_date, str):
            fiscal_year_end_date = date.fromisoformat(fiscal_year_end_date)
        return self.get_price_on_date(ticker, fiscal_year_end_date)

    def get_shares_outstanding(self, ticker: str) -> int | None:
        """Return the current shares outstanding from Yahoo, or None."""
        key = f"shares:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return int(cached)

        try:
            info = self._info(ticker)
            shares = info.get("sharesOutstanding")
            if shares is not None:
                shares = int(shares)
                self._set_cached(key, shares)
                return shares
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    # ------------------------------------------------------------------
    # additional MarketDataProvider methods (required by CompanyAnalysisService)
    # ------------------------------------------------------------------
    def get_market_cap(self, ticker: str) -> float | None:
        """Return the current market capitalization from Yahoo, or None."""
        key = f"market_cap:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            market_cap = info.get("marketCap")
            if market_cap is not None:
                market_cap = float(market_cap)
                self._set_cached(key, market_cap)
                return market_cap
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_enterprise_value(self, ticker: str) -> float | None:
        """Return the current enterprise value from Yahoo, or None."""
        key = f"enterprise_value:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            ev = info.get("enterpriseValue")
            if ev is not None:
                ev = float(ev)
                self._set_cached(key, ev)
                return ev
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_beta(self, ticker: str) -> float | None:
        """Return the current beta from Yahoo, or None."""
        key = f"beta:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            beta = info.get("beta")
            if beta is not None:
                try:
                    beta = float(beta)
                    self._set_cached(key, beta)
                    return beta
                except (TypeError, ValueError):
                    pass
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_dividend_yield(self, ticker: str) -> float | None:
        """Return the trailing annual dividend yield from Yahoo, or None.

        Yield is expressed as a decimal (e.g., 0.024 for 2.4%).
        """
        key = f"dividend_yield:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            # trailingAnnualDividendYield is a decimal; dividendYield is a percentage
            yield_ = info.get("trailingAnnualDividendYield")
            if yield_ is None:
                yield_ = info.get("dividendYield")
                if yield_ is not None:
                    yield_ = float(yield_) / 100.0
            if yield_ is not None:
                yield_ = float(yield_)
                self._set_cached(key, yield_)
                return yield_
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_dividend_rate(self, ticker: str) -> float | None:
        """Return the annual dividend rate (dollars per share) from Yahoo, or None."""
        key = f"dividend_rate:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            rate = info.get("dividendRate")
            if rate is not None:
                rate = float(rate)
                self._set_cached(key, rate)
                return rate
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_five_year_avg_dividend_yield(self, ticker: str) -> float | None:
        """Return the 5-year average dividend yield from Yahoo, or None."""
        key = f"dividend_yield_5y:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return float(cached)

        try:
            info = self._info(ticker)
            yld = info.get("fiveYearAvgDividendYield")
            if yld is not None:
                yld = float(yld) / 100.0
                self._set_cached(key, yld)
                return yld
        except Exception:  # noqa: BLE001, S110 — provider failure must not break analysis
            pass
        return None

    def get_market_snapshots(
        self,
        tickers: list[str],
        batch_size: int = 25,
        delay: float = 0.2,
        workers: int = 1,
        preflight: bool = True,
    ) -> dict[str, dict | None]:
        """Batch current market-quote snapshot fetch (Yahoo .info, one call).

        Each ticker yields the parsed Yahoo ``.info`` quote dict — which
        carries the price, market cap, enterprise value, beta and shares in a
        single request — so a whole universe can be snapshotted once and the
        per-ticker analysis can then run *without* any further network calls.
        Not cached itself (a new snapshot is requested on each call) but the
        derived ``current:{ticker}`` price and ``shares:{ticker}`` entries are
        warmed into the memory cache so downstream reads reuse identical
        values. Batching/pacing mirrors ``get_current_prices``. Nothing is
        persisted. Returns ``{TICKER: snapshot-dict-or-None}``.

        When ``preflight`` is true and a health function is configured, Yahoo
        is probed first: if it is unreachable the pipeline is skipped
        gracefully with a warning and an **empty** mapping is returned, so
        callers render market fields as N/A instead of classifying thousands
        of tickers as individually failed.
        """
        if preflight and self._health_fn is not None:
            health = self.yahoo_available()
            if health is not None and not getattr(health, "available", True):
                logger.warning(
                    "Yahoo preflight unavailable (%s): skipping the market-snapshot "
                    "prefetch; price-derived metrics will be N/A",
                    getattr(health, "reason", "unknown"),
                )
                self._stage_status = {
                    "status": "aborted",
                    "aborted_reason": _abort_reason(health),
                    "aborted_after": 0,
                }
                return {}
        self._stage_status = {
            "status": "ok",
            "aborted_reason": None,
            "aborted_after": 0,
        }
        snapshots: dict[str, dict | None] = {}
        remaining = [t.upper() for t in tickers if t]
        fetched = 0
        while remaining:
            batch, remaining = remaining[:batch_size], remaining[batch_size:]
            try:
                if workers > 1:
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        for ticker, snap in zip(
                            batch, pool.map(self._fetch_market_snapshot, batch)
                        ):
                            snapshots[ticker] = snap
                else:
                    for ticker in batch:
                        snapshots[ticker] = self._fetch_market_snapshot(ticker)
            except PriceStageAbort as abort:
                # A provider-wide refusal: stop the stage instead of working
                # through the remaining universe pointlessly.
                self._stage_status = {
                    "status": "aborted",
                    "aborted_reason": abort.reason,
                    "aborted_after": abort.after,
                }
                logger.error(
                    "price stage aborted after %d tickers: %s (%s)",
                    abort.after,
                    abort.reason,
                    abort.detail,
                )
                return snapshots
            fetched += len(batch)
            if remaining and delay > 0:
                time.sleep(delay)

        for ticker, snap in snapshots.items():
            if not snap:
                continue
            price = _snapshot_price(snap)
            if price is not None:
                self._set_cached(f"current:{ticker}", float(price))
            shares = snap.get("sharesOutstanding")
            if shares is not None:
                try:
                    self._set_cached(f"shares:{ticker}", int(shares))
                except (TypeError, ValueError):
                    pass
        return snapshots

    def price_failure_counts(self) -> dict[str, int]:
        """Per-category tally of the price failures seen by this instance.

        Categories are the ones :meth:`classify_price_failure` returns, plus
        ``no_yahoo`` for the tickers that were never attempted because the
        preflight proved the provider unreachable. The workflow copies this
        into the run state and the report, so a run explains its N/A market
        columns with numbers instead of only log lines.
        """
        if self._metrics is None:
            return {}
        getter = getattr(self._metrics, "price_failures", None)
        if not callable(getter):
            return {}
        try:
            return dict(getter())
        except Exception:  # noqa: BLE001 — telemetry must never break a run
            return {}

    def _record_yahoo(
        self,
        *,
        latency_ms: float | None = None,
        retries: int = 0,
        reason: str | None = None,
    ) -> None:
        """Record one Yahoo HTTP attempt in the run telemetry (never fatal)."""
        if self._metrics is None:
            return
        try:
            self._metrics.record(
                "yahoo", latency_ms=latency_ms, retries=retries, reason=reason
            )
        except Exception:  # noqa: BLE001, S110 — telemetry must never break a fetch
            pass

    def yahoo_available(self, *, force: bool = False):
        """Preflight Yahoo (see backend/services/yahoo_health.py).

        Returns a :class:`YahooHealth` when a health function is configured,
        ``None`` when the preflight is not wired (treated as "proceed").
        """
        if self._health_fn is None:
            return None
        try:
            health = self._health_fn(force=force)
        except Exception as exc:  # noqa: BLE001 — a broken probe never fails a run
            logger.warning("Yahoo preflight error: %s", exc)
            return None
        self._last_health = health
        return health

    def last_health(self):
        """The most recent preflight outcome, or None if never probed."""
        return self._last_health

    def _note_price_failure(self, category: str, count: int = 1) -> None:
        """Tally one price failure category in the run telemetry."""
        if self._metrics is None:
            return
        note = getattr(self._metrics, "note_price_failure", None)
        if not callable(note):
            return
        try:
            note(category, count)
        except Exception:  # noqa: BLE001, S110 — telemetry must never break a run
            pass

    def _yahoo_is_known_down(self) -> str | None:
        """Reason when a previous probe proved Yahoo unreachable, else None.

        No HTTP call: this only reads the preflight cache, so once a run knows
        Yahoo is down the per-ticker fetches degrade to N/A immediately instead
        of burning three attempts plus backoff per ticker (throttling is not
        per-symbol, so retrying thousands of times cannot help).
        """
        if self._health_fn is None:
            return None
        try:
            from backend.services.yahoo_health import cached_yahoo_health

            cached = cached_yahoo_health()
        except Exception:  # noqa: BLE001 — never let telemetry break a fetch
            return None
        if cached is not None and not cached.available:
            return cached.reason
        return None

    def _fetch_market_snapshot(self, ticker: str) -> dict | None:
        """One Yahoo .info parse for ``ticker``, or None on failure.

        The .info quote summary is far more resilient than the chart endpoint
        used for history() — it keeps working for lightly-traded names and
        delisted-with-data issues — but transients are handled with retries
        and slightly longer delays to avoid triggering rate limits.

        **Non-transient refusals are not retried.** A 429 (rate limit) or a 401
        (invalid crumb) is answered identically forever, so retrying burns
        three attempts and 3 s of backoff per ticker for nothing, and turns one
        refusal into thousands. Those abort the ticker immediately and, once
        ``abort_after`` consecutive tickers fail the same way, raise
        :class:`PriceStageAbort` to stop the whole stage.
        """
        if self._yahoo_is_known_down():
            self._note_non_transient(ABORT_REASON_OTHER, ticker)
            return None
        for attempt in range(3):
            started = time.time()
            reason = None
            non_transient = False
            try:
                info = self._info(ticker, retries=False)
                if isinstance(info, dict) and info:
                    self._record_yahoo(
                        latency_ms=(time.time() - started) * 1000.0,
                        retries=1 if attempt else 0,
                    )
                    self._note_transient_success()
                    return info
                reason = "empty quote summary"
            except Exception as exc:  # noqa: BLE001 — transient Yahoo errors
                non_transient, status, reason = classify_fetch_exception(exc)
                if non_transient:
                    self._record_yahoo(
                        latency_ms=(time.time() - started) * 1000.0,
                        reason=reason,
                    )
                    self._note_non_transient(
                        ABORT_REASON_401 if status == 401 else ABORT_REASON_429, ticker
                    )
                    return None
                reason = str(exc)
            self._record_yahoo(
                latency_ms=(time.time() - started) * 1000.0,
                retries=1 if attempt else 0,
                reason=reason,
            )
            # Exponential backoff: 1s, 2s between retries
            wait_time = 1.0 * (2**attempt)
            logger.debug(
                "Yahoo .info attempt %d failed for %s, retrying in %.1fs",
                attempt + 1,
                ticker,
                wait_time,
            )
            time.sleep(wait_time)
        return None

    # ------------------------------------------------------------------
    # non-transient failure tracking (stage abort)
    # ------------------------------------------------------------------
    def _note_non_transient(self, reason: str, ticker: str = "") -> None:
        """Count one non-transient refusal and abort the stage at the threshold.

        A handful of consecutive 401/429 is not a provider outage — it can be
        one bad symbol — so a *run* of them is required before the stage gives
        up. The streak resets on any successful fetch.
        """
        with self._abort_lock:
            if self._abort_reason != reason:
                self._abort_reason = reason
                self._abort_streak = 0
            self._abort_streak += 1
            streak = self._abort_streak
        self._note_price_failure(
            PRICE_FAILURE_NO_YAHOO if reason == ABORT_REASON_OTHER else reason
        )
        if self.abort_after and streak >= self.abort_after:
            raise PriceStageAbort(
                reason, f"consecutive failures on {ticker or 'yahoo'}", after=streak
            )

    def _note_transient_success(self) -> None:
        with self._abort_lock:
            self._abort_reason = None
            self._abort_streak = 0

    def price_stage_status(self) -> dict:
        """Outcome of the last :meth:`get_market_snapshots` call."""
        return dict(self._stage_status)

    def configure(
        self,
        *,
        metrics=None,
        health_fn=None,
        abort_after: int | None = None,
    ) -> PriceService:
        """Attach run telemetry, the Yahoo preflight and the abort threshold.

        ``abort_after`` is the number of consecutive non-transient failures
        (429/401) that stops the whole price stage. ``0`` or ``None`` disables
        the abort and keeps the old retry-everything behaviour.
        """
        if metrics is not None or health_fn is not None:
            if metrics is not None:
                self._metrics = metrics
            if health_fn is not None:
                self._health_fn = health_fn
        if abort_after is not None:
            self.abort_after = max(0, int(abort_after))
        return self

    # ------------------------------------------------------------------
    # failure categorization
    # ------------------------------------------------------------------
    def classify_price_failure(
        self,
        ticker: str,
        known_ticker: Callable[[str], bool | None] | None = None,
    ) -> str:
        """Categorize a failed quote fetch for ``ticker``.

        Yahoo's chart endpoint emits ``possibly delisted; no price data found``
        for transient rate-limit windows on very liquid names (CBOE, BBY,

        - ``yahoo_glitch``  — a fresh probe *does* find data: the original
          failure was transient (rate limiting / empty window). Reported as a
          warning; the company is analyzed with market fields N/A.
        - ``mapping``       — Yahoo has no data at all AND ``known_ticker``
          says the symbol is not a known listed company: the universe entry
          cannot be resolved to a company (universe/mapping gap). Reported as
          an error.
        - ``delisted``       — ``known_ticker`` says the company IS listed but
          Yahoo has no data anywhere: genuinely unquoted (delisted /
          suspended). Skipped with an INFO log only.
        - ``unknown``        — no Yahoo data and no listing opinion
          available; treated like delisted but surfaced for follow-up.

        ``known_ticker`` is optional and must be side-effect free; when it is
        omitted the mapping/delisted split degrades to ``unknown``.

        ``delisted`` is only ever concluded when Yahoo is actually answering.
        A provider-wide problem produces no data for *every* symbol, and
        reporting a throttle as "15 of 15 companies are delisted" is worse
        than useless: it hides a rate limit behind a data-quality claim. When
        the preflight says Yahoo is unreachable (or has failed recently), the
        verdict is ``unknown`` with the reason recorded.

        The verdict is tallied in the run telemetry (see
        :meth:`price_failure_counts`) so a run can report its failure mix
        without re-reading the logs.
        """
        ticker = ticker.upper()
        if self._probe_has_data(ticker):
            return self._tally(PRICE_FAILURE_GLITCH)
        known: bool | None = None
        if known_ticker is not None:
            try:
                known = known_ticker(ticker)
            except Exception:  # noqa: BLE001 — listing lookup must not break
                known = None
        if not self._yahoo_is_answering():
            # A provider-wide outage explains "no data" far better than a
            # per-symbol verdict, and it must not be recorded as delisting.
            return self._tally(PRICE_FAILURE_UNKNOWN)
        if known is False:
            return self._tally(PRICE_FAILURE_MAPPING)
        if known is True:
            return self._tally(PRICE_FAILURE_DELISTED)
        return self._tally(PRICE_FAILURE_UNKNOWN)

    def _yahoo_is_answering(self) -> bool:
        """Whether Yahoo can be assumed available for a per-symbol verdict.

        Uses the preflight outcome when one exists (no extra request): if the
        probe found the provider unreachable, or the chart probe itself just
        failed for a transport reason, no per-symbol conclusion is safe.
        """
        health = self.last_health()
        if health is not None and not getattr(health, "available", True):
            return False
        try:
            return self._probe_has_data("AAPL")
        except Exception:  # noqa: BLE001 — an unhealthy provider is not "delisted"
            return False

    def _tally(self, category: str) -> str:
        """Record one classified failure and return its category."""
        self._note_price_failure(category)
        return category

    def note_no_yahoo(self, count: int) -> None:
        """Record that ``count`` tickers were skipped because Yahoo was down.

        Distinct from ``yahoo_glitch``: no attempt was made (the preflight
        already proved the provider unreachable), so re-classifying them would
        be a waste of probes and would report a throttle as a data problem.
        """
        self._note_price_failure(PRICE_FAILURE_NO_YAHOO, count)

    def _probe_has_data(self, ticker: str) -> bool:
        """True when Yahoo can currently quote ``ticker`` at all.

        Tries the resilient quote summary (.info) first, then the chart
        endpoint (history) as a fallback — either proves the earlier failure
        was transient.
        """
        for attempt in (1, 2):
            try:
                info = self._info(ticker)
                if isinstance(info, dict) and info.get("quoteType") is not None:
                    return True
            except Exception:  # noqa: BLE001, S110 — probe must never raise
                pass
            if attempt == 1:
                time.sleep(0.75)
        try:
            hist = yf.Ticker(ticker).history(period="1d")
            if hist is not None and not hist.empty:
                return True
        except Exception:  # noqa: BLE001, S110 — probe must never raise
            pass
        return False

    def get_split_adjustment(self, ticker: str, target_date: date) -> float:
        """Return the split multiplier converting a value at ``target_date``
        to today's split-adjusted basis.

        Yahoo Finance returns *split-adjusted* historical prices, i.e. prices
        expressed per *current* share count. But fundamentals such as the
        shares outstanding reported in financial statements are *as-of* the
        reporting date, before later stock splits. Mixing the two corrupts
        per-share metrics (EPS, P/E, FCF yield).

        For a period reported on ``target_date`` the multiplier is the product
        of every split ratio that happened *after* that date. Multiplying
        as-reported shares by this factor yields shares on the same (current)
        basis as the split-adjusted price.

        Returns 1.0 when there is no split data (or on provider failure), so
        callers can safely fall back to the as-reported numbers.

        ``target_date`` may also be given as an ISO string or as an integer
        fiscal year; an integer is resolved to December 31 of that year,
        matching the convention used by ``get_price_at_fiscal_year_end``.
        """
        if isinstance(target_date, str):
            target_date = date.fromisoformat(target_date)
        elif isinstance(target_date, int):
            target_date = date(target_date, 12, 31)

        splits = self._fetch_splits(ticker)
        if not splits:
            return 1.0

        multiplier = 1.0
        for split_date, ratio in splits:
            # yfinance reports the split as (shares after) / (shares before),
            # e.g. 4.0 for a 4:1 split, so shares multiply by `ratio`.
            if split_date > target_date and ratio:
                multiplier *= float(ratio)
        return multiplier

    def _fetch_splits(self, ticker: str) -> list[tuple[date, float]]:
        """Fetch the stock split history (date, ratio) for a ticker.

        Ratios are Yahoo's 'Stock Splits' values, i.e. the multiplier applied to the
        share count (4.0 for a 4:1 split, 7.0 for a 7:1 split). The result is
        cached per ticker for the TTL.
        """
        key = f"splits:{ticker.upper()}"
        cached = self._get_cached(key)
        if cached is not None:
            return list(cached)

        try:
            series = _yf_call(
                lambda: yf.Ticker(ticker).splits, description=f"splits {ticker}"
            )
            result: list[tuple[date, float]] = []
            if series is not None and not series.empty:
                for idx, ratio in series.items():
                    d = (
                        idx.date()
                        if isinstance(idx, datetime)
                        else date.fromisoformat(str(idx))
                    )
                    result.append((d, float(ratio)))
            self._set_cached(key, tuple(result))
            return result
        except Exception:  # noqa: BLE001 — provider failure must not break analysis
            return []

    # ------------------------------------------------------------------
    # yfinance internals (kept separate for easy mocking in tests)
    # ------------------------------------------------------------------
    def _fetch_current_price(self, ticker: str) -> float | None:
        """Latest close for ``ticker``, or None on failure.

        Calls go through :func:`_yf_call` (throttle + bounded retries), so a
        transient 429 no longer drops the quote. The failure reason is stored
        for ``refresh`` to report after the retries are exhausted.
        """
        from backend.services.price_providers import get_breaker, providers_for_fetch

        breaker = get_breaker()
        for provider in providers_for_fetch():
            try:
                bar = provider.fetch_current(ticker)
                if bar is not None and bar.get("close") is not None:
                    breaker.record_success(provider.name)
                    return float(bar["close"])
            except Exception as exc:  # noqa: BLE001 — try the next provider
                breaker.record_failure(provider.name, exc)
                logger.debug(
                    "Price provider %s failed for %s: %s; trying the next one",
                    provider.name,
                    ticker,
                    exc,
                )

        if self._yahoo_is_known_down():
            return None
        started = time.time()
        try:

            def _fetch_frame():
                frame = yf.Ticker(ticker).history(period="1d")
                if frame is None or frame.empty:
                    raise _EmptyFrame("empty history frame")
                return frame

            hist = _yf_call(_fetch_frame, description=f"price {ticker}")
            self._record_yahoo(latency_ms=(time.time() - started) * 1000.0, retries=0)
            self._last_error.pop(str(ticker).upper(), None)
            return float(hist["Close"].iloc[-1])
        except Exception as exc:  # noqa: BLE001 — reported, never raised here
            _non_transient, status, reason = classify_fetch_exception(exc)
            self._last_error[str(ticker).upper()] = (
                RATE_LIMIT_REASON if status == 429 else f"{type(exc).__name__}: {exc}"
            )
        self._record_yahoo(
            latency_ms=(time.time() - started) * 1000.0,
            retries=RETRY_ATTEMPTS - 1,
            reason=reason,
        )
        return None

    def _fetch_historical_prices(
        self,
        ticker: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[tuple[date, float]]:
        # Optional providers (FMP / Tiingo) when configured. They are tried in
        # order; any failure is logged and the next one runs. Yahoo remains the
        # final fallback below and the default when no key is configured.
        from backend.services.price_providers import get_breaker, providers_for_fetch

        breaker = get_breaker()
        for provider in providers_for_fetch():
            try:
                bars = provider.fetch_historical(
                    ticker,
                    (start_date or date(2000, 1, 1)).isoformat(),
                    (end_date or datetime.now(tz=UTC).date()).isoformat(),
                )
                if bars:
                    prices = [
                        (bar["date"], float(bar["close"]))
                        for bar in bars
                        if isinstance(bar.get("date"), date)
                        and bar.get("close") is not None
                    ]
                    if prices:
                        breaker.record_success(provider.name)
                        self._last_error.pop(str(ticker).upper(), None)
                        return prices
            except Exception as exc:  # noqa: BLE001 — try the next provider
                breaker.record_failure(provider.name, exc)
                logger.debug(
                    "Price provider %s failed for %s: %s; trying the next one",
                    provider.name,
                    ticker,
                    exc,
                )

        try:
            kwargs: dict[str, object] = {}
            if start_date is not None:
                kwargs["start"] = start_date
            if end_date is not None:
                kwargs["end"] = end_date
            hist = _yf_call(
                lambda: yf.Ticker(ticker).history(**kwargs),
                description=f"history {ticker}",
            )
            if hist is None or hist.empty:
                return []

            prices: list[tuple[date, float]] = []
            for idx, row in hist.iterrows():
                try:
                    d = idx.date()
                except Exception:  # noqa: BLE001
                    d = date.fromisoformat(str(idx))
                close = row.get("Close")
                if close is None:
                    continue
                try:
                    prices.append((d, float(close)))
                except (TypeError, ValueError):
                    continue
            self._last_error.pop(str(ticker).upper(), None)
            return prices
        except Exception as exc:  # noqa: BLE001 — a failed fetch is an empty series
            _non_transient, status, _reason = classify_fetch_exception(exc)
            self._last_error[str(ticker).upper()] = (
                RATE_LIMIT_REASON if status == 429 else f"{type(exc).__name__}: {exc}"
            )
            return []


def get_price_service() -> PriceService:
    """Get or create a PriceService instance (process-level singleton).

    In demo mode the singleton is a ``DemoPriceService``: same interface,
    answers from ``data/demo/prices.json`` and never calls the network.
    """
    global _PRICE_SERVICE
    if _PRICE_SERVICE is None:
        from backend.services.demo_mode import DemoPriceService, is_demo

        _PRICE_SERVICE = DemoPriceService() if is_demo() else PriceService()
    return cast(PriceService, _PRICE_SERVICE)


_PRICE_SERVICE: Any = None


if __name__ == "__main__":
    service = PriceService()
    for ticker in ("AAPL", "MSFT"):
        price = service.get_current_price(ticker)
        print(f"{ticker}: current price = {price}")
        fy_end = service.get_price_at_fiscal_year_end(ticker, 2023)
        print(f"{ticker}: FY2023 price ~ {fy_end}")


def _abort_reason(health) -> str:
    """Machine-readable abort reason for a failed preflight."""
    status = getattr(health, "http_status", None)
    if status == 429:
        return ABORT_REASON_429
    if status == 401:
        return ABORT_REASON_401
    return ABORT_REASON_OTHER
