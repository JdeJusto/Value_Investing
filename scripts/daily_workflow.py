#!/usr/bin/env python3
"""Daily fundamentals + valuation workflow.

1. (optional) Targeted SEC refresh in Financial-DataBase — only the analyzed
   tickers are checked for staleness and only the stale ones are synced
   (per-CIK `sec sync`); the full universe is never synced wholesale. A
   per-run cap (--max-refresh, default 200) defers the least-recent
   companies to later runs.
2. Screen a configurable universe (default config/universe.csv) with
   real-time prices (fetched in batches ONLY for the analyzed tickers,
   never persisted).
3. Evaluate alerts (BUY_SIGNAL / SELL_WARNING / TRIGGER_EVENT) against the
   previous day's state.
4. Compute the eight-methodology consensus and write
   data/consensus/consensus_YYYY-MM-DD.json.
5. Write data/reports/daily_YYYY-MM-DD.md and persist the new state.

Flags:
  --dry-run         estimate staleness (read-only, no sync) and print the
                    report without writing any file
  --no-update       skip the SEC refresh but still screen + write report/state
  --limit N         analyze only the first N tickers of the universe
  --universe        named subset (sp500, nasdaq100, sp500,nasdaq100,
                    russell2000, european, all) or a path to a universe file
  --max-refresh N   cap the number of stale companies SEC-synced per run
                    (default 200; the most-recently-synced are prioritized)
  --resume          resume an interrupted run from the per-run checkpoint
                    (data/reports/daily_run_state.json; default). Completed
                    tickers are not refreshed again and transient refresh
                    failures are retried; the report/analysis is recomputed
                    for the whole universe.
  --no-resume       archive any previous run state and start a fresh run
  --run-id ID       resume a specific run id (live state or archived copy)
  --refresh         force a targeted SEC refresh of the analyzed tickers
  --no-refresh      skip the targeted SEC refresh entirely
  --freshness-hours override the freshness threshold (default: 168)

Interruptions (SIGTERM/SIGINT) finish the current ticker, flush the run
state atomically and exit 0; a SIGKILL/power loss leaves the last flushed
state, which the next run resumes. See docs/runbook_daily.md.
"""

import argparse
import csv
import logging
import os
import signal
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # dotenv is optional; env vars may be set externally
    load_dotenv = None

from backend.logging_config import configure_logging
from backend.services._retry import RETRYABLE_ERRORS, with_retry
from backend.services.price_service import (
    PRICE_FAILURE_DELISTED,
    PRICE_FAILURE_GLITCH,
    PRICE_FAILURE_MAPPING,
    get_price_service,
)
from backend.services.run_state import (
    RUN_STATE_FILENAME,
    RunState,
    is_transient_failure,
    options_fingerprint,
)
from backend.services.sec_health import check_sec_availability
from backend.services.yahoo_health import check_yahoo_availability

if load_dotenv is not None:
    load_dotenv()

logger = logging.getLogger("daily_workflow")

#: Last stage entered by the run; reported by the top-level error handler so a
#: mid-run crash does not say "failed to start".
_current_stage = "init"


def _set_stage(stage: str) -> None:
    """Record the stage about to run (module-level for the error handler)."""
    global _current_stage
    _current_stage = stage


# Master universe produced by scripts/build_universe.py. Named --universe
# subsets (sp500 / nasdaq100 / russell2000 / european / all) are filtered
# from this file by the source_index column.
MASTER_UNIVERSE = "config/universe.csv"
MAX_REFRESH_DEFAULT = 200
# Quote-summary prefetch tolerates higher concurrency than history() bursts
# (a 100-ticker probe saw 0 failures up to 6 workers).
SNAPSHOT_WORKERS_CAP = 6
NAMED_UNIVERSE_TOKENS = frozenset({"sp500", "nasdaq100", "russell2000", "european"})
# source_index tokens naming European indices (--universe european).
EUROPEAN_INDEX_SOURCES = frozenset(
    {
        "FTSE100",
        "DAX40",
        "CAC40",
        "IBEX35",
        "FTSE_MIB",
        "AEX",
        "SMI",
        "OMXS30",
        "OMXC25",
    }
)

# Pre-stage health checks probe SEC and Yahoo before their network stages so a
# provider outage becomes a clear per-stage skip instead of a burst of doomed
# requests. The timeout is deliberately short (3s): a slow provider must never
# hold the run hostage. The probes reuse the existing domain-aware preflights
# (backend/services/{sec,yahoo}_health.py) — no second mechanism.
HEALTH_CHECK_TIMEOUT_S = 3.0

# Process exit codes returned by main() and propagated by
# scripts/run_daily_on_boot.sh (which must never mask them). The boot wrapper
# exits with the same code, so a systemd/ops alert fires on 1 or 2.
# See docs/runbook_daily.md.
EXIT_OK = 0  # every stage ran
EXIT_PARTIAL = 1  # a network stage was skipped (provider down / retries exhausted)
EXIT_FAILED = 2  # the run could not start (broken config / unreachable database)


def _exit_code(stage_skipped: bool, json_fallback: bool = False) -> int:
    """EXIT_PARTIAL when a network stage was skipped or the JSON fallback
    served incomplete fundamentals, otherwise EXIT_OK."""
    return EXIT_PARTIAL if (stage_skipped or json_fallback) else EXIT_OK


def _repository_label(repository: object) -> str:
    """Human label for the fundamentals repository used by this run."""
    name = type(repository).__name__
    return {
        "FinancialDatabaseRepository": "Financial-DataBase",
        "SqlAlchemyFinancialRepository": "PostgreSQL",
        "JsonFinancialRepository": "JSON fallback",
        "DemoFinancialRepository": "demo",
    }.get(name, name)


def _report_path(out_dir: Path, report_date: date, *, degraded: bool) -> Path:
    """Pick the report path without clobbering a better same-day report.

    A degraded run (network stage skipped or legacy JSON fallback) writes a
    suffixed file when today's report already exists, so the healthy run's
    output survives. A healthy rerun still overwrites the canonical file.
    """
    path = out_dir / f"daily_{report_date.isoformat()}.md"
    if degraded and path.exists():
        return (
            out_dir
            / f"daily_{report_date.isoformat()}_{datetime.now():%H%M%S}_partial.md"  # noqa: DTZ005 — local stamp matches the local report date
        )
    return path


def _raise_if_transient(health) -> None:
    """Raise ``ConnectionError`` for a transient (no-HTTP-status) verdict.

    A probe that timed out or could not connect (no HTTP status) is worth the
    shared helper's retry; an HTTP verdict (403/429/5xx) is final and must not
    be retried — hammering a rate limit only makes it worse.
    """
    if not health.available and getattr(health, "http_status", None) is None:
        raise ConnectionError(health.reason)


def _retry_sleep(delay: float) -> None:
    """Backoff sleep for the probes (indirection so tests can patch it out)."""
    time.sleep(delay)


@with_retry(attempts=3, base_delay=0.5, sleep=_retry_sleep)
def _probe_sec() -> bool:
    """One SEC reachability probe; a transient failure raises (for the retry)."""
    health = check_sec_availability(timeout=HEALTH_CHECK_TIMEOUT_S, attempts=1)
    _raise_if_transient(health)
    return health.available


@with_retry(attempts=3, base_delay=0.5, sleep=_retry_sleep)
def _probe_yahoo() -> bool:
    """One Yahoo reachability probe; a transient failure raises (for the retry)."""
    health = check_yahoo_availability(timeout=HEALTH_CHECK_TIMEOUT_S, attempts=1)
    _raise_if_transient(health)
    return health.available


def _check_sec() -> bool:
    """True when SEC is reachable; False (never raises) when it is not."""
    try:
        return _probe_sec()
    except RETRYABLE_ERRORS:
        logger.warning("SEC health check failed after retries — treating as down")
        return False
    except Exception as exc:  # noqa: BLE001 — a broken probe must not fail the run
        logger.warning("SEC health check errored (%s) — treating as down", exc)
        return False


def _check_yahoo() -> bool:
    """True when Yahoo is reachable; False (never raises) when it is not."""
    try:
        return _probe_yahoo()
    except RETRYABLE_ERRORS:
        logger.warning("Yahoo health check failed after retries — treating as down")
        return False
    except Exception as exc:  # noqa: BLE001 — a broken probe must not fail the run
        logger.warning("Yahoo health check errored (%s) — treating as down", exc)
        return False


def _precheck_sec(args) -> bool:
    """Probe SEC before its network stage; True when the stage must be skipped.

    ``--dry-run`` only estimates staleness from the database (no SEC request)
    and ``--no-update`` skips the refresh outright, so neither is probed.
    """
    if getattr(args, "no_update", False) or getattr(args, "dry_run", False):
        return False
    if _check_sec():
        return False
    logger.warning(
        "SEC unreachable (pre-stage health check) — skipping the targeted SEC "
        "refresh; analysis continues with the stored fundamentals"
    )
    return True


def _precheck_yahoo(args) -> bool:
    """Probe Yahoo before its network stage; True when the stage must be skipped.

    ``--no-prices`` disables the stage entirely, so it is not probed. The
    verdict is cached by the shared preflight, so the price service's own
    preflight reuses it instead of issuing a second request.
    """
    if getattr(args, "no_prices", False):
        return False
    if _check_yahoo():
        return False
    logger.warning(
        "Yahoo unreachable (pre-stage health check) — the price stage will be "
        "skipped by the preflight and market fields will be N/A"
    )
    return True


def _load_universe(path: str) -> list[str]:
    """Tickers from a CSV (ticker,cik,company_name,source_index) universe file.

    A plain text file (one ticker per line, '#' comments) is still accepted
    for backward compatibility.
    """
    with open(path, encoding="utf-8") as handle:
        first = handle.readline().strip()
    if first and "," in first:
        with open(path, encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames and "ticker" in reader.fieldnames:
                tickers = [
                    row["ticker"].strip().upper()
                    for row in reader
                    if row.get("ticker", "").strip()
                ]
                if tickers:
                    return tickers
    with open(path, encoding="utf-8") as handle:
        tickers = [
            line.strip().upper()
            for line in handle
            if line.strip() and not line.lstrip().startswith("#")
        ]
    if not tickers:
        raise SystemExit(f"ERROR: no tickers in universe file '{path}'")
    return tickers


def _row_sources(source_index: str) -> set[str]:
    """source_index column -> set of index tokens (legacy BOTH expanded)."""
    sources = {s.strip() for s in source_index.split(",") if s.strip()}
    if "BOTH" in sources:
        sources = (sources - {"BOTH"}) | {"SP500", "NASDAQ100"}
    return sources


def resolve_universe(spec: str, master_path: str = MASTER_UNIVERSE) -> list[str]:
    """Resolve a ``--universe`` value into a ticker list.

    ``spec`` may be a file path (existing behaviour — the file is loaded
    verbatim) or one of the named subsets:

      sp500              only rows whose source_index contains SP500
      nasdaq100          only rows whose source_index contains NASDAQ100
      sp500,nasdaq100    the union (default — the classic ~500 universe)
      russell2000        only Russell 2000 rows
      european           only SEC-filing European companies
      all                every row of the master file

    Named subsets are filtered from the master universe file
    (config/universe.csv, built by scripts/build_universe.py) by their
    source_index column, preserving file order.
    """
    if spec and os.path.isfile(spec):
        return _load_universe(spec)

    tokens = (
        {t.strip().lower() for t in spec.split(",") if t.strip()} if spec else set()
    )
    if not tokens or "all" in tokens:
        if not os.path.isfile(master_path):
            raise SystemExit(
                f"ERROR: master universe file not found: {master_path}. "
                "Run scripts/build_universe.py (after the fetch scripts)."
            )
        return _load_universe(master_path)

    invalid = tokens - NAMED_UNIVERSE_TOKENS
    if invalid:
        raise SystemExit(
            f"ERROR: unknown --universe subset(s): {', '.join(sorted(invalid))}. "
            f"Valid subsets: {', '.join(sorted(NAMED_UNIVERSE_TOKENS))}, all, "
            "or a path to a universe file."
        )
    if not os.path.isfile(master_path):
        raise SystemExit(
            f"ERROR: master universe file not found: {master_path}. "
            "Run scripts/build_universe.py (after the fetch scripts)."
        )

    tickers: list[str] = []
    seen: set[str] = set()
    with open(master_path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            ticker = (row.get("ticker") or "").strip().upper()
            if not ticker:
                continue
            sources = _row_sources(row.get("source_index") or "")
            matched = (
                ("sp500" in tokens and "SP500" in sources)
                or ("nasdaq100" in tokens and "NASDAQ100" in sources)
                or ("russell2000" in tokens and "Russell2000" in sources)
                or ("european" in tokens and bool(sources & EUROPEAN_INDEX_SOURCES))
            )
            if matched and ticker not in seen:
                seen.add(ticker)
                tickers.append(ticker)
    if not tickers:
        raise SystemExit(
            f"ERROR: no tickers matched --universe {spec!r} in {master_path}"
        )
    return tickers


def _run_targeted_refresh(
    universe: list[str],
    args,
    *,
    skip: set[str] | None = None,
    progress_cb=None,
    metrics=None,
) -> str:
    """Targeted per-CIK SEC refresh of ONLY the analyzed tickers.

    Replaces the old blanket ``sec update-incremental`` (which scanned the
    whole ~8k-company Financial-DataBase): the on-demand refresh service
    resolves each analyzed ticker's CIK and syncs just the stale companies
    of this universe, degrading gracefully per company. In dry-run mode it
    only estimates staleness (read-only), it never syncs.

    ``skip`` excludes tickers a resumed run must not refresh again
    (completed in a previous run, or permanent data failures); transient
    failures are not skipped, so they get another chance.
    ``progress_cb`` is forwarded to the refresh service for checkpointing.
    """
    from backend.services.refresh_service import (
        RefreshService,
        load_refresh_config,
    )

    start = time.time()
    force = getattr(args, "refresh", False)
    no_refresh = getattr(args, "no_refresh", False)
    freshness_hours = getattr(args, "freshness_hours", None)
    max_refresh = getattr(args, "max_refresh", None)
    refresh_workers = getattr(args, "refresh_workers", None)
    config = load_refresh_config()
    if refresh_workers:
        config.refresh_workers = max(1, int(refresh_workers))
    service = RefreshService(
        config=config,
        fdb_repo_path=str(Path(args.fdb_dir).resolve()),
        metrics=metrics,
    )

    skip = skip or set()
    eligible = [t for t in universe if t not in skip]

    if args.dry_run:
        stale, fresh, unknown = service.check_freshness(
            eligible, max_age_hours=freshness_hours
        )
        elapsed = time.time() - start
        return (
            f"SEC refresh (dry-run estimate): {len(stale)} stale of "
            f"{len(eligible)} analyzed · {len(fresh)} fresh · "
            f"{len(unknown)} unmapped ({elapsed:.0f}s)"
        )

    # Cap: with more stale companies than --max-refresh, refresh only those
    # with the most recent filings and defer the rest to the next run. The
    # cap never applies to an explicit --refresh (force).
    pool = list(eligible)
    deferred: list[str] = []
    stale_count = 0
    fresh_list: list[str] = []
    unknown_list: list[str] = []
    if max_refresh is not None and not force:
        stale_ranked, fresh_list, unknown_list = service.staleness_ranked(
            eligible, max_age_hours=freshness_hours
        )
        stale_count = len(stale_ranked)
        if stale_count > max_refresh:
            pool = stale_ranked[:max_refresh]
            deferred = stale_ranked[max_refresh:]
            logger.info(
                "refresh cap: %d stale > max-refresh %d — refreshing the %d "
                "most-recently-synced and deferring %d to the next run",
                stale_count,
                max_refresh,
                len(pool),
                len(deferred),
            )

    result = service.ensure_fresh_and_prices(
        list(pool),
        force=force,
        max_age_hours=freshness_hours,
        skip_refresh=no_refresh or None,
        fetch_prices=False,  # the workflow prefetches prices separately below
        progress_cb=progress_cb,
    )
    elapsed = time.time() - start

    if max_refresh is not None and not force:
        parts = []
        parts.append(f"{len(result.refreshed)} refreshed")
        if result.failed:
            parts.append(f"{len(result.failed)} failed")
        parts.append(f"{stale_count} stale")
        # staleness_ranked returns LISTS (fresh / unknown); the status line
        # must report their counts, not the ticker lists.
        parts.append(f"{len(fresh_list)} fresh")
        if unknown_list:
            parts.append(f"{len(unknown_list)} unmapped")
        if deferred:
            parts.append(f"{len(deferred)} deferred (--max-refresh)")
        parts.append(f"{elapsed:.0f}s")
    else:
        parts = [
            f"{len(result.refreshed)} refreshed",
            f"{len(result.skipped)} fresh/skipped",
        ]
        if result.failed:
            parts.append(f"{len(result.failed)} failed")
        parts.append(f"{elapsed:.0f}s")
    if getattr(result, "sec_skipped_reason", None):
        parts.append("SEC unavailable — refresh skipped")
    status = "SEC refresh (targeted): " + " · ".join(parts)

    if result.failed:
        for ticker, reason in result.failed[:10]:
            logger.warning("refresh failed %s: %s", ticker, reason)
        if len(result.failed) > 10:
            logger.warning("... and %d more refresh failures", len(result.failed) - 10)
    for note in result.notes:
        logger.warning("refresh note: %s", note)

    return status


def _open_run_state(args, universe: list[str]):
    """Create, load or archive the per-run checkpoint for this invocation.

    Returns ``None`` for --dry-run, which must not touch disk. Explicit
    ``--run-id`` resumes the stored run (live state or archive) even if the
    current options differ; otherwise a stored run with the same universe
    and options is continued, and anything else is archived first.
    """
    if args.dry_run:
        return None

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / RUN_STATE_FILENAME
    options = options_fingerprint(args)
    target_id = getattr(args, "run_id", None)

    if target_id:
        state = RunState.find(out_dir, target_id)
        if state is None:
            raise SystemExit(
                f"ERROR: no run state for --run-id {target_id!r} in {out_dir} "
                "(looked for the live state and the archive)"
            )
        if not state.matches(universe_spec=args.universe, options=options):
            logger.warning(
                "--run-id %s: stored universe/options differ from this "
                "invocation — resuming the stored run anyway (explicit request)",
                target_id,
            )
        logger.info(
            "resuming run %s: stage=%s completed=%d/%d failed=%d",
            state.run_id,
            state.current_stage,
            len(state.completed),
            state.total_tickers,
            len(state.failed),
        )
        return state

    state = RunState.load(path) if path.exists() else None

    if state is not None and not args.resume:
        archived = state.archive()
        logger.info("--no-resume: archived run %s to %s", state.run_id, archived.name)
        state = None

    if state is not None and not state.matches(
        universe_spec=args.universe, options=options
    ):
        archived = state.archive()
        logger.warning(
            "previous run %s has a different universe/options — archived to "
            "%s; starting fresh",
            state.run_id,
            archived.name,
        )
        state = None

    if state is None:
        state = RunState.create(
            path,
            universe_spec=args.universe,
            options=options,
            total_tickers=len(universe),
        )
        logger.info(
            "new run %s (%d tickers, universe=%s)",
            state.run_id,
            len(universe),
            args.universe,
        )
        return state

    logger.info(
        "resume: run %s stage=%s completed=%d/%d failed=%d — continuing",
        state.run_id,
        state.current_stage,
        len(state.completed),
        state.total_tickers,
        len(state.failed),
    )
    return state


def _resume_skip_set(run_state) -> set[str]:
    """Tickers a resumed run must NOT refresh again.

    ``completed`` (already analyzed end-to-end) plus refresh failures with a
    permanent (data) reason. Transient refresh failures are deliberately not
    included: a resume is exactly when they get retried.
    """
    if run_state is None:
        return set()
    permanent_refresh = {
        ticker
        for ticker, reason in run_state.failed.items()
        if reason.startswith("refresh:") and not is_transient_failure(reason)
    }
    return run_state.completed_set | permanent_refresh


def _run(args) -> int:
    """Run the workflow and return its process exit code (EXIT_OK/PARTIAL)."""
    from backend.app.cli import (
        build_analysis_service,
        build_financial_repository,
    )
    from backend.providers.snapshot import SnapshotMarketProvider
    from backend.screener.screener_service import ScreenerService
    from backend.services.daily_report_service import (
        DailyReport,
        alert_to_dict,
        build_markdown,
        load_state,
        render_alerts,
        save_state,
        trim_state,
    )
    from backend.services.price_cache import PriceCache

    report_date = (
        date.fromisoformat(args.date) if args.date else datetime.now().date()  # noqa: DTZ005 — the report follows the local calendar day
    )
    start_time = time.time()
    # Set when a pre-stage provider health check skips a network stage; the run
    # is then PARTIAL (EXIT_PARTIAL). See docs/runbook_daily.md.
    stage_skipped = False
    _set_stage("load_universe")
    universe = resolve_universe(args.universe)
    if args.limit:
        universe = universe[: args.limit]
        logger.info("constrained to first %d tickers of the universe", args.limit)
    logger.info("universe loaded: %d tickers", len(universe))

    # Robust background running: the per-run checkpoint
    # (data/reports/daily_run_state.json) is updated after every completed
    # ticker so an interrupted run — SIGTERM, crash, power loss — resumes
    # without redoing finished work. --resume is the default; --no-resume
    # archives the previous state and starts fresh.
    stop_event = threading.Event()
    run_state = _open_run_state(args, universe)
    resume_skip = _resume_skip_set(run_state)
    if resume_skip:
        logger.info(
            "resume: %d tickers excluded from the refresh pool "
            "(completed or permanent refresh failures)",
            len(resume_skip),
        )

    def _shutdown_requested() -> bool:
        return stop_event.is_set()

    def _clean_shutdown() -> bool:
        """Flush the checkpoint and stop cleanly when a signal asked for it."""
        if not _shutdown_requested():
            return False
        if run_state is not None:
            run_state.save()
            logger.warning(
                "shutdown requested — state saved (run %s, %d completed, "
                "stage %s); resume with --resume",
                run_state.run_id,
                len(run_state.completed),
                run_state.current_stage,
            )
            print(
                f"Shutdown requested: state saved (run {run_state.run_id}); "
                "resume with --resume"
            )
        return True

    if run_state is not None:

        def _on_signal(signum, _frame):
            if not stop_event.is_set():
                logger.warning(
                    "received %s — finishing the current ticker, then saving state",
                    signal.Signals(signum).name,
                )
            stop_event.set()

        signal.signal(signal.SIGTERM, _on_signal)
        signal.signal(signal.SIGINT, _on_signal)

    # Phase timing — a lightweight wall-clock trace of the workflow so runs
    # can be benchmarked and regressions spotted (refresh / prices / analysis
    # / alerts / report). Cost is negligible.
    timings: dict[str, float] = {}
    tick = time.time()

    fdb_repo = build_financial_repository()
    repository_label = _repository_label(fdb_repo)
    json_fallback = repository_label == "JSON fallback"
    if json_fallback:
        logger.error(
            "fundamentals served by the legacy JSON store — coverage is "
            "incomplete and the report will be marked as degraded"
        )
    price_service = get_price_service()
    cache: dict[str, dict | None] = {}

    # Run telemetry: per-company SEC sync counts/retries/throttling and
    # per-attempt Yahoo counters (backend/services/network_metrics.py). They
    # end up in the run state and the report; nothing else reads them.
    from backend.services.network_metrics import NetworkMetrics

    network_metrics = NetworkMetrics()
    if price_service is not None:
        # Wire the Yahoo preflight + telemetry into the shared price service
        # (get_price_service() is a process-level singleton), so both the batch
        # prefetch and the single-price calls of the analysis are covered, and
        # a 429/401 streak can abort the stage instead of retrying 2 528
        # doomed tickers.
        price_service.configure(
            metrics=network_metrics,
            health_fn=check_yahoo_availability,
            abort_after=_price_abort_threshold(),
        )

    # Fundamentals cache: skips the per-ticker database read (the ~96 % of the
    # analysis cost) when neither the company's facts nor the analysis version
    # changed. Price-derived metrics are always recomputed from the live
    # snapshot below, so a cache hit can never serve stale market data.
    # The same entry also caches the per-year DB lookups (shares outstanding,
    # fiscal-year-end) under the same fingerprint, which is what the valuation
    # and validation commands read.
    from backend.services.analysis_cache import AnalysisCache

    analysis_cache = AnalysisCache(repository=fdb_repo, enabled=not args.no_cache)
    attach = getattr(fdb_repo, "attach_analysis_cache", None)
    if callable(attach):
        attach(analysis_cache)
    if not args.no_cache:
        logger.info(
            "fundamentals cache: %s (version %s)",
            analysis_cache.directory,
            analysis_cache.version,
        )

    # One Yahoo quote-summary (.info) request per ticker carries price, market
    # cap, enterprise value, beta and shares — prefetched once here so the
    # parallel analysis below runs with *zero* further network calls. With
    # --no-prices the provider is empty and all market fields degrade to
    # N/A (truly network-free).
    #
    # Overlap: snapshot prices do NOT depend on the SEC sync, so the prefetch
    # runs in a background thread *while* the targeted refresh runs and the
    # Yahoo phase is hidden under the sync phase (the longest stage). The
    # thread's own duration is still reported as ``prices`` so timings stay
    # honest; ``prices_critical`` is how much of it actually blocked the run.
    prefetch_thread: threading.Thread | None = None
    prefetch_result: dict = {}

    def _do_prefetch() -> None:
        t0 = time.time()
        try:
            snapshot_workers = min(args.workers, SNAPSHOT_WORKERS_CAP)
            logger.info(
                "prefetching market snapshots (.info) for %d tickers "
                "(batch=%d, delay=%.2fs, workers=%d) [overlapped with refresh]",
                len(universe),
                args.batch_size,
                args.batch_delay,
                snapshot_workers,
            )
            snapshots = price_service.get_market_snapshots(
                list(universe),
                batch_size=args.batch_size,
                delay=args.batch_delay,
                workers=snapshot_workers,
            )
            prefetch_result["snapshots"] = snapshots
            unavailable = [t for t, s in snapshots.items() if s is None]
            prefetch_result["provider"] = SnapshotMarketProvider(snapshots)
            prefetch_result["failures"] = _classify_price_failures(
                unavailable, price_service, fdb_repo
            )
        except BaseException as exc:  # noqa: BLE001 — re-raised on join
            prefetch_result["exc"] = exc
        finally:
            prefetch_result["elapsed"] = time.time() - t0

    # Pre-stage health check: probe Yahoo before the price stage so an outage
    # is visible up front and the run is marked partial. The verdict is cached
    # by the shared preflight, so the price service's own preflight below reuses
    # it rather than issuing a second request (and keeps the streak telemetry).
    if _precheck_yahoo(args):
        stage_skipped = True

    if not args.no_prices:
        prefetch_thread = threading.Thread(target=_do_prefetch, daemon=True)
        prefetch_thread.start()

    # Targeted SEC refresh of ONLY the analyzed tickers (stale companies via
    # per-CIK `sec sync`). Dry-run computes a read-only staleness estimate;
    # --no-update skips the refresh but still screens + writes. The snapshot
    # prefetch above runs concurrently because prices are independent of it.
    # A pre-stage SEC health check skips the stage (and marks the run partial)
    # when EDGAR is unreachable, instead of spawning a burst of doomed syncs.
    _set_stage("sec_refresh")
    if args.no_update:
        sec_update_status = "SEC refresh: skipped (--no-update)"
    elif _precheck_sec(args):
        stage_skipped = True
        sec_update_status = "SEC refresh: skipped (SEC unreachable)"
    else:

        def _refresh_progress(ticker: str, status) -> None:
            """Checkpoint each attempted sync (transient failures retried
            by the next resumed run)."""
            if run_state is None:
                return
            run_state.note_progress("refresh", ticker)
            if status is not True:
                run_state.add_failed(ticker, f"refresh: {status}")

        sec_update_status = _run_targeted_refresh(
            universe,
            args,
            skip=resume_skip,
            progress_cb=_refresh_progress if run_state is not None else None,
            metrics=network_metrics,
        )
    timings["refresh"] = time.time() - tick
    tick = time.time()
    _set_stage("prices")
    if stage_skipped:
        logger.warning(
            "one or more network stages were skipped by a health check — "
            "this run is partial"
        )
    if run_state is not None:
        # Telemetry as soon as the refresh stage is over, so a long run shows
        # the SEC numbers in the checkpoint without waiting for the report.
        run_state.note_network(network_metrics.snapshot())

    if prefetch_thread is not None:
        prefetch_thread.join()
        if "exc" in prefetch_result:
            raise prefetch_result["exc"]
        market_provider = prefetch_result.get("provider", SnapshotMarketProvider({}))
        price_failures = prefetch_result.get("failures", {})
        timings["prices"] = prefetch_result.get("elapsed", 0.0)
        # wall time that blocked the run after the refresh (≈0 when the
        # prefetch finished during the sync phase)
        timings["prices_critical"] = time.time() - tick
    else:
        market_provider = SnapshotMarketProvider({})
        price_failures = {}
        timings["prices"] = 0.0
    tick = time.time()

    # stage_outcome is also read for the report below even when there is no
    # run state (--dry-run), so it must exist outside that block.
    stage_outcome: dict = {}
    if run_state is not None:
        snapshots = prefetch_result.get("snapshots") or {}
        run_state.set_stage("prices")
        run_state.set_prices_fetched(sum(1 for value in snapshots.values() if value))
        run_state.note_network(network_metrics.snapshot())
        # Per-category failure tally for this stage. When the preflight proved
        # Yahoo unreachable, nothing was attempted: that is recorded as
        # no_yahoo for the whole universe instead of re-probing 2 528 symbols.
        failure_counts = dict(price_service.price_failure_counts())
        if not snapshots and not args.no_prices:
            note_no_yahoo = getattr(price_service, "note_no_yahoo", None)
            if callable(note_no_yahoo):
                note_no_yahoo(len(universe))
            failure_counts = dict(price_service.price_failure_counts())
        run_state.set_prices_stage(len(universe), failure_counts)
        status_fn = getattr(price_service, "price_stage_status", None)
        if callable(status_fn):
            stage_outcome = status_fn()
            run_state.set_price_stage_status(
                stage_outcome.get("status", "ok"),
                stage_outcome.get("aborted_reason"),
                stage_outcome.get("aborted_after", 0),
            )
        if stage_outcome.get("status") == "aborted":
            logger.warning(
                "price stage aborted after %s tickers: %s",
                stage_outcome.get("aborted_after"),
                stage_outcome.get("aborted_reason"),
            )

    # Yahoo rate-limit streak: a 429 is a silent failure (the run completes
    # with every price column N/A), so consecutive days are counted and
    # alerted once the threshold is reached. --no-prices skips the streak
    # entirely: it never tried, so it cannot report success.
    yahoo_streak_state: dict = {}
    from backend.services.yahoo_streak import (
        YahooStreakTracker,
        is_rate_limit,
        load_alerts_config,
    )

    # Always enabled: this is provider health, not an analysis cache, so it is
    # deliberately NOT tied to --no-cache.
    streak_tracker = YahooStreakTracker(threshold=load_alerts_config())
    if not args.no_prices:
        getter = getattr(price_service, "last_health", None)
        health = getter() if callable(getter) else None
        if health is not None and not getattr(health, "available", True):
            update = streak_tracker.record_failure(
                getattr(health, "reason", ""),
                rate_limited=is_rate_limit(health),
            )
        elif health is not None:
            update = streak_tracker.record_success()
        else:
            # No preflight was wired: nothing observed, nothing counted.
            update = None
        if update is not None:
            yahoo_streak_state = update.state
            if update.alert_triggered:
                logger.warning(
                    "Yahoo rate limit alert raised after %d consecutive runs",
                    update.consecutive_failures,
                )
            elif update.recovered:
                logger.info("Yahoo preflight recovered; rate-limit alert cleared")
    if _clean_shutdown():
        return _exit_code(stage_skipped)
    if run_state is not None:
        run_state.set_stage("analysis")
    _set_stage("analysis")

    analysis_service = build_analysis_service(
        market_provider=market_provider, analysis_cache=analysis_cache
    )

    # Thread-safe progress counter: logs every 100 analyzed tickers so large
    # universes stay visibly alive during the analysis phase.
    _progress_lock = threading.Lock()
    _progress = {"done": 0}

    def analyzer(ticker: str):
        if _shutdown_requested():
            # Signal received: do not start new work. In-flight tickers
            # finish normally and the checkpoint keeps everything already
            # done, so the next run resumes here.
            return cache.get(ticker)
        if ticker not in cache:
            try:
                result = analysis_service.analyze(ticker)
            except Exception as e:  # noqa: BLE001
                logger.warning("analyze failed for %s: %s", ticker, e)
                result = None
                if run_state is not None:
                    run_state.add_failed(ticker, f"analysis: {e}")
            else:
                if run_state is not None:
                    if result is None:
                        run_state.add_failed(ticker, "analysis: no data")
                    else:
                        run_state.add_completed(ticker)
            cache[ticker] = result
            if run_state is not None:
                run_state.note_progress("analysis", ticker)
            with _progress_lock:
                _progress["done"] += 1
                done = _progress["done"]
            if done % 100 == 0:
                logger.info("analysis progress: %d / %d tickers", done, len(universe))
        return cache[ticker]

    # Real-time price enrichment served from the warm cache above, fetched
    # only for the analyzed universe.
    screener = ScreenerService(
        analyzer=analyzer,
        universe=universe,
        price_service=price_service,
        no_prices=args.no_prices,
        workers=args.workers,
        price_cache=PriceCache(),
    )
    _set_stage("screener")
    screened = screener.run()
    logger.info("screened %d of %d tickers", len(screened), len(universe))
    logger.info("fundamentals cache: %s", analysis_cache.stats)
    timings["analysis"] = time.time() - tick
    tick = time.time()

    if _clean_shutdown():
        return _exit_code(stage_skipped)

    previous = (
        {} if args.dry_run else load_state(str(Path(args.out) / "daily_state.json"))
    )

    # Alerts are evaluated over the whole universe because the TRIGGER_EVENT
    # floors are calibrated cross-sectionally, so the cache replays the whole
    # stored list (keyed by day + run id + a digest of the alert inputs) rather
    # than evaluating company by company. A resumed run with unchanged inputs
    # therefore produces exactly the same alerts, without re-emitting them.
    from backend.services.alerts_cache import AlertsCache, input_digest

    alerts_cache = AlertsCache(enabled=not args.no_cache)
    alerts_digest = input_digest(cache, previous)
    alerts_dicts = alerts_cache.get(
        report_date, run_state.run_id if run_state is not None else "-", alerts_digest
    )
    if alerts_dicts is not None:
        from backend.alerts.alert_engine import Alert

        alerts = [
            Alert(
                ticker=item.get("ticker", ""),
                alert_type=item.get("alert_type", ""),
                reason=list(item.get("reason") or []),
                confidence=item.get("confidence", ""),
            )
            for item in alerts_dicts
        ]
        logger.info(
            "alerts: reusing %d cached alerts (run %s)",
            len(alerts),
            run_state.run_id if run_state is not None else "-",
        )
    else:
        _set_stage("alerts")
        alerts = run_alerts(cache, previous)
        alerts_cache.put(
            report_date,
            run_state.run_id if run_state is not None else "-",
            alerts_digest,
            alerts,
            as_dict=alert_to_dict,
        )
        logger.info("alerts: %s", alerts_cache.stats())
    # The engine appends alerts in analysis-completion order, which follows the
    # parallel workers and therefore differs between two runs of the same day.
    # Sort once, here, so the report, the cached list and the persisted state
    # are byte-comparable across runs. The parallel computation is untouched.
    alerts = sort_alerts(alerts)
    if run_state is not None:
        run_state.set_alerts_generated(len(alerts))
    timings["alerts"] = time.time() - tick
    tick = time.time()

    # The consensus tab is backed by a separate, precomputed JSON artifact.
    # Keep it in the daily command so the normal full run refreshes the same
    # universe/date automatically. A consensus failure must not discard the
    # daily screening, alerts, or report that already completed successfully.
    consensus_path = None
    if not args.dry_run and not (stage_skipped or json_fallback):
        try:
            from scripts.compute_consensus_rankings import main as compute_consensus

            _set_stage("consensus")
            consensus_args = [
                "--universe",
                args.universe,
                "--date",
                report_date.isoformat(),
                "--workers",
                str(args.workers),
            ]
            if args.limit is not None:
                consensus_args.extend(["--limit", str(args.limit)])
            if args.no_prices:
                consensus_args.append("--no-prices")
            if compute_consensus(consensus_args) != 0:
                logger.warning("consensus update returned a non-zero status")
            else:
                consensus_path = (
                    Path("data/consensus") / f"consensus_{report_date.isoformat()}.json"
                )
                logger.info("consensus updated: %s", consensus_path)
        except Exception:
            logger.exception("consensus update failed; daily report is preserved")
    elif stage_skipped or json_fallback:
        logger.warning("degraded run: preserving existing consensus artifact")
    timings["consensus"] = time.time() - tick
    tick = time.time()

    def name_resolver(ticker: str) -> str | None:
        getter = getattr(fdb_repo, "get_company_name", None)
        if not getter:
            return None
        try:
            return getter(ticker)
        except Exception:  # noqa: BLE001 — name must never break the report
            return None

    rows = [_row_of(item, name_resolver) for item in screened[: args.top]]
    missing = sorted(tick for tick in universe if cache.get(tick) is None)
    dcf_rows = _dcf_rows_for_report(rows, args, fdb_repo, price_service)

    price_notes = []
    if args.no_prices:
        price_notes.append("prices not fetched (--no-prices); valuation may be N/A")
    else:
        unavailable = [item.ticker for item in screened if not (item.metrics or {})]
        if unavailable:
            price_notes.append(
                f"real-time price unavailable for: {', '.join(unavailable)}"
            )
        # Categorized price-fetch failures: glitches surface as warnings and
        # mapping gaps as errors in the report; delisted/unknown tickers are
        # skipped silently (INFO only) so a known-dead symbol never clutters
        # the daily report.
        glitches = sorted(
            t for t, c in price_failures.items() if c == PRICE_FAILURE_GLITCH
        )
        mapping_gaps = sorted(
            t for t, c in price_failures.items() if c == PRICE_FAILURE_MAPPING
        )
        undetermined = sorted(
            t
            for t, c in price_failures.items()
            if c
            not in (PRICE_FAILURE_GLITCH, PRICE_FAILURE_MAPPING, PRICE_FAILURE_DELISTED)
        )
        if glitches:
            price_notes.append(
                "Yahoo quote glitch (transient; analyzed with market fields N/A): "
                + ", ".join(glitches)
            )
        if mapping_gaps:
            price_notes.append(
                "ERROR — ticker not mapped to a listed company "
                "(universe/mapping gap): " + ", ".join(mapping_gaps)
            )
        if undetermined:
            price_notes.append(
                "no market data and listing state undetermined: "
                + ", ".join(undetermined)
            )

    network_snapshot = network_metrics.snapshot()
    logger.info("network: %s", network_metrics.summary())
    prices_stage = (
        {
            "processed": len(universe),
            "failures": dict(network_metrics.price_failures()),
        }
        if not args.no_prices
        else {"processed": 0, "failures": {}}
    )
    price_stage_outcome = (
        dict(stage_outcome)
        if stage_outcome
        else {
            "status": "ok",
            "aborted_reason": None,
            "aborted_after": 0,
        }
    )

    report = DailyReport(
        report_date=report_date,
        universe_size=len(universe),
        screened_count=len(screened),
        sec_update=sec_update_status,
        prices_mode=_prices_mode(args, price_service, prefetch_result),
        repository=repository_label,
        rows=rows,
        dcf_rows=dcf_rows,
        alerts=[alert_to_dict(a) for a in alerts],
        missing=missing,
        price_notes=price_notes,
        network=network_snapshot,
        prices_stage=prices_stage,
        price_stage=price_stage_outcome,
        yahoo_streak=yahoo_streak_state,
        runtime_seconds=time.time() - start_time,
    )
    _set_stage("report")
    body = build_markdown(report)
    timings["report"] = time.time() - tick
    timings["total"] = time.time() - start_time
    for name, elapsed in timings.items():
        logger.info("[timing] %s: %.1fs", name, elapsed)

    if args.dry_run:
        print("=== DRY-RUN — no files written ===")
        print(body)
        return _exit_code(stage_skipped, json_fallback=json_fallback)

    if run_state is not None:
        run_state.set_stage("report")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    degraded = stage_skipped or json_fallback
    report_path = _report_path(out_dir, report_date, degraded=degraded)
    if degraded and report_path.stem.endswith("_partial"):
        logger.warning(
            "degraded run: preserving the existing same-day report and "
            "writing %s instead",
            report_path,
        )
    report_path.write_text(body, encoding="utf-8")
    print(f"Report written: {report_path}")

    # Never let a degraded run (skipped network stage or JSON fallback) or a
    # limited run (--limit) destroy the daily_state baseline used for
    # SELL_WARNING comparison. A limited but healthy run merges its scores
    # into the existing baseline instead of replacing it.
    state_path = out_dir / "daily_state.json"
    if degraded:
        logger.warning(
            "degraded run (stage_skipped=%s, json_fallback=%s): preserving "
            "existing daily_state.json baseline",
            stage_skipped,
            json_fallback,
        )
    elif getattr(args, "limit", None):
        existing = load_state(str(state_path)) if state_path.exists() else {}
        existing_scores = (
            existing.get("scores", {}) if isinstance(existing, dict) else {}
        )
        merged_scores = {**existing_scores, **trim_state(cache)}
        save_state(str(state_path), merged_scores)
        logger.info(
            "limited run (--limit %d): merged %d scores into daily_state baseline",
            args.limit,
            len(trim_state(cache)),
        )
    else:
        save_state(str(state_path), trim_state(cache))
        print(f"State written: {state_path}")
    if consensus_path is not None:
        print(f"Consensus written: {consensus_path}")

    print(f"Timings: {_format_timings(timings)}")

    print(sec_update_status)
    print(f"Universe: {len(universe)} | Passed screen: {len(screened)}")
    if alerts:
        print("\nAlerts:")
        for line in render_alerts(alerts):
            print(line)
    else:
        print("No alerts.")

    if run_state is not None:
        run_state.note_network(network_snapshot)
        archived = run_state.complete()
        print(f"Run state archived: {archived}")

    return _exit_code(stage_skipped, json_fallback=json_fallback)


def _price_abort_threshold() -> int:
    """Consecutive non-transient Yahoo failures before the price stage stops."""
    from backend.services.refresh_service import load_refresh_config

    return load_refresh_config().price_abort_after_consecutive_non_transient


def sort_alerts(alerts: list):
    """Deterministic order for a list of Alert objects.

    Sorted by ticker, then alert type, then the first reason: a total order for
    practical purposes, so two runs of the same day produce the same report
    even though the alert engine walks the analyses in worker-completion order.
    """
    return sorted(
        alerts,
        key=lambda a: (
            a.ticker or "",
            a.alert_type or "",
            (a.reason[0] if getattr(a, "reason", None) else ""),
        ),
    )


def run_alerts(analyses: dict, previous: dict) -> list:
    """Evaluate the alert engine over the cached analyses."""
    from backend.alerts import run

    return run(analyses, previous or None)


def _classify_price_failures(
    unavailable: list[str],
    price_service,
    fdb_repo,
) -> dict[str, str]:
    """Categorize failed quote fetches and route them by severity.

    Returns ``{TICKER: category}`` and logs each failure once:

    - ``delisted``/``unknown`` — INFO only (silently skipped in the report);
    - ``yahoo_glitch``        — WARNING (transient; company is still screened
      with market fields N/A);
    - ``mapping``             — ERROR (universe ticker cannot be resolved to
      a listed company).

    Classification re-probes Yahoo per failed ticker (the failure itself is
    ambiguous — chart-endpoint rate limits trigger false ``possibly
    delisted`` noise on very liquid names), so it is parallelized with a
    small worker pool when more than one symbol failed.
    """
    from concurrent.futures import ThreadPoolExecutor

    known = getattr(fdb_repo, "has_active_listing", None)
    known_ticker = known if callable(known) else None

    failures: dict[str, str] = {}
    if not unavailable:
        return failures

    def _one(ticker: str) -> tuple[str, str]:
        return ticker, price_service.classify_price_failure(
            ticker, known_ticker=known_ticker
        )

    if len(unavailable) > 1:
        workers = min(4, len(unavailable))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for ticker, category in pool.map(_one, unavailable):
                failures[ticker] = category
    else:
        ticker = unavailable[0]
        failures[ticker] = _one(ticker)[1]

    for ticker in unavailable:
        category = failures[ticker]
        if category == PRICE_FAILURE_MAPPING:
            logger.error(
                "%s: ticker cannot be mapped to a listed company "
                "(universe/mapping gap)",
                ticker,
            )
        elif category == PRICE_FAILURE_GLITCH:
            logger.warning(
                "%s: transient Yahoo quote glitch (data available on retry)",
                ticker,
            )
        else:  # delisted / unknown — silently skipped, INFO only
            logger.info("skipping %s: no market data (%s)", ticker, category)
    return failures


def _prices_mode(args, price_service, prefetch_result: dict) -> str:
    """How the report header should describe this run's prices.

    The header used to say "real-time" whenever ``--no-prices`` was absent,
    which contradicted the ``## Price stage`` section when the Yahoo preflight
    had skipped the whole fetch. It now reports what actually happened:

    - ``no-prices``    — prices were never requested (``--no-prices``);
    - ``unavailable``  — the preflight found Yahoo unreachable, so every
      price-derived column is N/A;
    - ``real-time``    — quotes were fetched this run.

    A ``cached`` mode is understood by the renderer for a future
    intentionally-stale cache, but nothing produces it today: inventing a mode
    that cannot be emitted would be dead code.
    """
    if getattr(args, "no_prices", False):
        return "no-prices"
    snapshots = prefetch_result.get("snapshots") or {}
    if snapshots:
        return "real-time"
    getter = getattr(price_service, "last_health", None)
    health = getter() if callable(getter) else None
    if health is not None and not getattr(health, "available", True):
        return "unavailable"
    # No snapshots and no failed preflight: the fetch produced nothing for
    # another reason (all tickers unquoted). Say so rather than claim
    # real-time data.
    return "unavailable"


def _format_timings(timings: dict[str, float]) -> str:
    """Compact wall-clock summary: `refresh 12s · prices 34s · analysis 210s ...`."""
    order = ("refresh", "prices", "analysis", "alerts", "report", "total")
    parts = []
    for name in order:
        if name in timings:
            parts.append(f"{name} {timings[name]:.0f}s")
    return " · ".join(parts)


def _row_of(item, name_resolver=None) -> dict:
    metrics = item.metrics or {}
    return {
        "rank": item.rank,
        "ticker": item.ticker,
        "name": ordered_name_of(item)
        if name_resolver is None
        else name_resolver(item.ticker),
        "rating": item.rating,
        "total_score": item.total_score or 0.0,
        "rank_score": item.rank_score or 0.0,
        "price": metrics.get("price"),
        "per": metrics.get("per"),
        "fcf_yield": metrics.get("fcf_yield"),
        "ev_ebit": metrics.get("ev_ebit"),
        "signal": item.signal,
    }


def _dcf_dict(result) -> dict:
    """Compact DCF row for the daily report (not-from-canon)."""
    return {
        "ticker": result.ticker,
        "intrinsic": result.intrinsic_value_per_share,
        "price": result.current_price,
        "mos": result.margin_of_safety,
        "verdict": result.verdict,
        "reason": "; ".join(result.reasons) if result.reasons else "",
    }


def _dcf_rows_for_report(rows, args, fdb_repo, price_service) -> list[dict]:
    """Supplementary not-from-canon DCF block for the daily report.

    Runs only for the top ``dcf.daily_report_top_n`` tickers of this run
    (default 10) so the report stays fast. It reads only the fundamentals
    repository and the price service, NEVER reorders or rescues anything, and
    is skipped entirely when the user passes ``--no-dcf``, the config
    disables it, or prices were not fetched for this run.
    """
    if getattr(args, "no_dcf", False):
        return []
    if price_service is None:
        return []
    from backend.services.refresh_service import load_dcf_config

    cfg = load_dcf_config()
    if not cfg.in_daily_report:
        return []
    from backend.valuation.dcf import DCFValuation

    dcf = DCFValuation()
    result_rows: list[dict] = []
    for row in rows[: cfg.daily_report_top_n]:
        ticker = row.get("ticker", "")
        try:
            fundamentals = fdb_repo.get_best_available(ticker)
            result_rows.append(
                _dcf_dict(dcf.evaluate(ticker, fundamentals, price_service))
            )
        except Exception as e:  # noqa: BLE001 — the DCF must never break the daily run
            result_rows.append(
                {"ticker": ticker, "verdict": "ERROR", "reason": f"DCF failed: {e}"}
            )
    return result_rows


def ordered_name_of(item):
    """Company name when available, otherwise a simple placeholder."""
    try:
        from backend.adapters.database.repositories.company_repository import (
            CompanyRepository,
        )

        company = CompanyRepository().find_by_ticker(item.ticker)
        if company and company.name:
            return company.name
    except Exception:  # noqa: BLE001, S110
        pass
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="daily_workflow.py")
    p.add_argument(
        "--universe",
        default="sp500",
        help="Universe to screen: a named subset (sp500, nasdaq100, "
        "sp500,nasdaq100, russell2000, european, all — filtered from "
        "config/universe.csv) or a path to a universe file "
        "(default: sp500)",
    )
    p.add_argument(
        "--out",
        default="data/reports",
        help="Directory for reports and state (default: data/reports)",
    )
    p.add_argument("--date", default=None, help="Report date (YYYY-MM-DD)")
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Analyze only the first N tickers of the universe",
    )
    p.add_argument(
        "--batch-size",
        type=int,
        default=25,
        help="Price-fetch batch size (default: 25)",
    )
    p.add_argument(
        "--batch-delay",
        type=float,
        default=0.2,
        help="Seconds to pause between price-fetch batches (default: 0.2)",
    )
    p.add_argument(
        "--workers",
        type=int,
        default=int(os.getenv("WORKFLOW_WORKERS", "4")),
        help="Parallel workers for price prefetch and analysis "
        "(default: 4; override with WORKFLOW_WORKERS)",
    )
    p.add_argument(
        "--refresh-workers",
        type=int,
        default=None,
        help="Concurrent targeted SEC syncs during refresh "
        "(default: config/refresh.yaml refresh_workers, 2)",
    )
    p.add_argument(
        "--no-update",
        action="store_true",
        help="Skip the SEC refresh but still screen + write",
    )
    refresh_group = p.add_mutually_exclusive_group()
    refresh_group.add_argument(
        "--refresh",
        action="store_true",
        help="Force a targeted SEC refresh of the analyzed tickers even when fresh",
    )
    refresh_group.add_argument(
        "--no-refresh",
        action="store_true",
        help="Skip the targeted SEC refresh entirely (stale companies stay stale)",
    )
    p.add_argument(
        "--freshness-hours",
        type=int,
        default=None,
        help="Override the freshness threshold (hours) for the targeted SEC refresh "
        "(default: 168)",
    )
    p.add_argument(
        "--max-refresh",
        type=int,
        default=MAX_REFRESH_DEFAULT,
        help=f"Cap stale companies SEC-synced per run, most-recent-synced "
        f"first (default: {MAX_REFRESH_DEFAULT}; ignored with --refresh/force)",
    )
    resume_group = p.add_mutually_exclusive_group()
    resume_group.add_argument(
        "--resume",
        dest="resume",
        action="store_true",
        default=True,
        help="Resume an interrupted run from data/reports/daily_run_state.json "
        "(default): completed tickers are not refreshed again and transient "
        "refresh failures are retried",
    )
    resume_group.add_argument(
        "--no-resume",
        dest="resume",
        action="store_false",
        help="Archive any previous run state and start a fresh run",
    )
    p.add_argument(
        "--run-id",
        default=None,
        help="Resume the specific run id (live state or archived copy)",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip the SEC update and write nothing; print the report",
    )
    p.add_argument(
        "--no-prices",
        action="store_true",
        help="Do not fetch real-time prices (valuation may be N/A)",
    )
    p.add_argument(
        "--no-cache",
        action="store_true",
        help="Ignore the fundamentals cache (data/cache/analysis) and re-read "
        "every company's financials from Financial-DataBase",
    )
    p.add_argument("--top", type=int, default=20, help="Top rows in the table")
    p.add_argument(
        "--no-dcf",
        action="store_true",
        help="Skip the supplementary DCF valuation section (not-from-canon)",
    )
    p.add_argument(
        "--fdb-dir",
        default=os.getenv("FDB_DIR", "../Financial-DataBase"),
        help="Financial-DataBase repo directory",
    )
    p.add_argument(
        "--fdb-python",
        default=None,
        help="Python of the Financial-DataBase venv (default: <fdb-dir>/.venv/bin/python)",
    )
    p.add_argument("--verbose", action="store_true")
    return p


def _configure_logging(verbose: bool) -> None:
    """Install the shared JSON logging config for the workflow.

    Reuses :func:`backend.logging_config.configure_logging` (no second
    logger): every line becomes a JSON object so the boot-run log
    (``logs/run_<date>.log``) is machine-readable. ``--verbose`` lowers the
    level to DEBUG; the default is INFO.
    """
    configure_logging(level="DEBUG" if verbose else "INFO")


def main() -> int:
    """Parse args, run the workflow and return its exit code.

    EXIT_OK (0) when every stage ran, EXIT_PARTIAL (1) when a network stage was
    skipped, EXIT_FAILED (2) when the run could not start. ``--help`` and the
    universe/config errors raised by :func:`resolve_universe` keep their own
    ``SystemExit`` (argparse conventions).
    """
    args = build_parser().parse_args()
    _configure_logging(args.verbose)
    if args.fdb_python is None:
        args.fdb_python = str(Path(args.fdb_dir) / ".venv" / "bin" / "python")
    try:
        return _run(args)
    except KeyboardInterrupt:
        print("Interrupted.")
        return 130
    except SystemExit:
        # Argument parsing and configuration errors already carry a sensible
        # code; do not rewrite them.
        raise
    except Exception:
        logger.exception("workflow failed at stage '%s'", _current_stage)
        print(f"Workflow failed at stage '{_current_stage}': see the log for details")
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
