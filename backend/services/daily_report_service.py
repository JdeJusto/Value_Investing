"""Daily report assembly: markdown builder and alert-state persistence.

Kept free of providers so it can be unit tested without network or a
database. The daily_workflow script feeds it the analysis outputs.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from backend.alerts.alert_engine import Alert

logger = logging.getLogger("backend.daily_report")

ALERT_LABELS = {
    "BUY_SIGNAL": "Buy signal",
    "SELL_WARNING": "Sell warning",
    "TRIGGER_EVENT": "Trigger event",
}


@dataclass
class DailyReport:
    report_date: date
    universe_size: int = 0
    screened_count: int = 0
    sec_update: str = "skipped"
    prices_mode: str = "real-time"
    rows: list[dict] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    price_notes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    network: dict = field(default_factory=dict)
    prices_stage: dict = field(default_factory=dict)
    price_stage: dict = field(default_factory=dict)
    yahoo_streak: dict = field(default_factory=dict)
    runtime_seconds: float = 0.0
    # Which repository served fundamentals this run ("Financial-DataBase",
    # "PostgreSQL", "JSON fallback", "demo"). A degraded source is visible in
    # the report header instead of hiding behind a healthy-looking coverage.
    repository: str = "Financial-DataBase"
    # Supplementary not-from-canon DCF rows for the report (precomputed by
    # the daily workflow; rendered after `## Alerts`, before `## Missing data`).
    dcf_rows: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "date": self.report_date.isoformat(),
            "universe_size": self.universe_size,
            "screened_count": self.screened_count,
            "sec_update": self.sec_update,
            "prices_mode": self.prices_mode,
            "rows": self.rows,
            "alerts": self.alerts,
            "missing": self.missing,
            "price_notes": self.price_notes,
            "notes": self.notes,
            "network": self.network,
            "prices_stage": self.prices_stage,
            "price_stage": self.price_stage,
            "yahoo_streak": self.yahoo_streak,
            "runtime_seconds": self.runtime_seconds,
            "repository": self.repository,
            "dcf_rows": self.dcf_rows,
        }


STATE_VERSION = 1


def load_state(path: str) -> dict:
    """Load the previous-run state (empty when absent or corrupt).

    A corrupt file is quarantined next to ``path`` so the previous good
    baseline is never silently overwritten by a truncated write.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
            return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, OSError) as exc:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        corrupted = Path(path).with_name(f"{Path(path).name}.corrupt-{stamp}")
        try:
            os.replace(path, corrupted)
        except OSError:
            pass
        logger.warning(
            "Quarantined corrupt state file %s -> %s (%s)", path, corrupted, exc
        )
        return {}


def save_state(path: str, state: dict) -> None:
    """Persist the current state atomically for the next run's SELL_WARNING compare.

    The write uses a unique temp file + fsync + atomic replace so a crash or
    a concurrent workflow can never leave a half-written baseline behind.
    """
    payload = {
        "date": datetime.now(UTC).date().isoformat(),
        "version": STATE_VERSION,
        "scores": state,
    }
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.",
        suffix=".tmp",
        dir=os.path.dirname(path) or ".",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def trim_state(analyses: dict[str, dict]) -> dict:
    """Keep only the bare minimum needed for SELL_WARNING comparisons."""
    trimmed: dict[str, dict] = {}
    for ticker, item in analyses.items():
        if not item:
            continue
        composite = item.get("composite_score") or {}
        if composite.get("total_score") is None:
            continue
        trimmed[ticker] = {"composite_score": dict(composite)}
    return trimmed


def alert_to_dict(alert: Alert) -> dict:
    return {
        "ticker": alert.ticker,
        "alert_type": alert.alert_type,
        "reason": alert.reason,
        "confidence": alert.confidence,
    }


def _fmt(value: Any, kind: str) -> str:
    if value is None:
        return "N/A"
    if kind == "dollar":
        return f"${value:,.0f}"
    if kind == "ratio":
        return f"{value:.1f}"
    if kind == "pct":
        return f"{value:.1%}"
    if kind == "score":
        return f"{value:.1f}"
    return str(value)


def _coverage_pct(report: DailyReport) -> str:
    if report.universe_size <= 0:
        return "0%"
    return f"{report.screened_count / report.universe_size:.0%}"


def build_markdown(report: DailyReport) -> str:
    lines: list[str] = []
    lines.append(f"# Daily report — {report.report_date.isoformat()}")
    lines.append("")
    lines.append(report.sec_update)
    lines.append("")

    lines.append(
        f"Universe screened: **{report.universe_size}** companies "
        f"| prices: **{report.prices_mode}** "
        f"| repository: **{report.repository}**"
    )
    lines.append("")
    lines.append(
        f"Screened results that passed: **{report.screened_count}**"
        f" | coverage: **{_coverage_pct(report)}**"
    )
    lines.append("")
    if report.runtime_seconds:
        lines.append(f"Runtime: **{report.runtime_seconds:.0f}s**")
        lines.append("")

    # The "never persisted" guarantee holds for every mode that touched prices,
    # so it is stated whenever the run asked for them at all.
    if report.prices_mode != "no-prices":
        lines.append(
            "> Real-time prices are fetched from Yahoo Finance into an "
            "in-memory cache only at request time — **no price is ever "
            "persisted** to any database (the Financial-DataBase `prices` "
            "table is untouched by Value Investing)."
        )
        lines.append("")

    if report.prices_mode == "unavailable":
        lines.append(
            "> Prices were **not** available for this run: the Yahoo "
            "preflight found the provider unreachable, so every "
            "price-derived column below is N/A. See `## Price stage` "
            "for the failure breakdown."
        )
        lines.append("")

    if report.network:
        lines.append("## Network")
        lines.append("")
        net = report.network
        sec_throttled = int(net.get("sec_403_count", 0)) + int(
            net.get("sec_429_count", 0)
        )
        lines.append(
            f"SEC company syncs: **{net.get('sec_requests', 0)}** "
            f"(retries {net.get('sec_retries', 0)}, "
            f"HTTP 403/429 {sec_throttled}, "
            f"avg {_fmt(net.get('avg_sec_latency_ms', 0), 'number')} ms) | "
            f"Yahoo requests: **{net.get('yahoo_requests', 0)}** "
            f"(retries {net.get('yahoo_retries', 0)}, "
            f"avg {_fmt(net.get('avg_yahoo_latency_ms', 0), 'number')} ms)"
        )
        lines.append("")
        lines.append(
            "> SEC counters are per company sync (VI delegates the HTTP "
            "requests to the Financial-DataBase subprocess); Yahoo "
            "counters are per HTTP attempt."
        )
        lines.append("")

    stage = report.prices_stage or {}
    failures = (stage.get("failures") or {}) if isinstance(stage, dict) else {}
    if stage or failures:
        processed = int(stage.get("processed", 0) or 0)
        lines.append("## Price stage")
        lines.append("")
        lines.append(f"Tickers processed: **{processed}**")
        lines.append("")
        if failures:
            # Stable order: the categories the engine can produce, then any
            # extra one a future classifier might add.
            known = ("yahoo_glitch", "mapping", "delisted", "unknown", "no_yahoo")
            parts = [
                f"{name}: {int(failures.get(name, 0))}"
                for name in known
                if name in failures
            ]
            parts += [
                f"{name}: {int(count)}"
                for name, count in sorted(failures.items())
                if name not in known
            ]
            lines.append("Failures by category — " + " · ".join(parts))
        else:
            lines.append("Failures by category — none")
        lines.append("")
        if int(failures.get("no_yahoo", 0) or 0) and not any(
            failures.get(name, 0)
            for name in ("yahoo_glitch", "mapping", "delisted", "unknown")
        ):
            lines.append(
                "> Every price-derived field is N/A because the Yahoo "
                "preflight found the provider unreachable "
                "(`no_yahoo`); no per-ticker probe was attempted."
            )
            lines.append("")

    stage_state = report.price_stage or {}
    if str(stage_state.get("status", "ok")) == "aborted":
        reason = stage_state.get("aborted_reason") or "yahoo_unavailable"
        after = int(stage_state.get("aborted_after", 0) or 0)
        label = {
            "yahoo_429": "Yahoo 429 (rate limit)",
            "yahoo_401": "Yahoo 401 (invalid crumb)",
        }.get(reason, "Yahoo unavailable")
        lines.append(
            f"> **Price stage aborted after {after} tickers due to {label}.** "
            "Those failures are not transient, so the stage stopped instead of "
            "retrying the rest of the universe; market fields are N/A for it."
        )
        lines.append("")

    streak = report.yahoo_streak or {}
    if streak.get("alerted"):
        from backend.services.yahoo_streak import StreakUpdate

        lines_of_alert = StreakUpdate(state=streak).report_lines()
        if lines_of_alert:
            title = (
                "## ⚠️ Yahoo Rate Limit Alert"
                if streak.get("rate_limited", True)
                else "## ⚠️ Yahoo Unavailable Alert"
            )
            lines.append(title)
            lines.append("")
            lines.extend(lines_of_alert)
            lines.append("")

    if report.rows:
        lines.append("## Screened")
        header = (
            "| # | Ticker | Company | Rating | Score | Rank | Price | P/E | "
            "FCF yield | EV/EBIT | Signal |"
        )
        lines.append(header)
        lines.append("|" + "---|" * 11)
        for row in report.rows:
            lines.append(
                "| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
                    row.get("rank", ""),
                    row.get("ticker", ""),
                    (row.get("name") or "N/A")[:24],
                    row.get("rating") or "N/A",
                    _fmt(row.get("total_score"), "score"),
                    _fmt(row.get("rank_score"), "score"),
                    _fmt(row.get("price"), "ratio"),
                    _fmt(row.get("per"), "ratio"),
                    _fmt(row.get("fcf_yield"), "pct"),
                    _fmt(row.get("ev_ebit"), "ratio"),
                    row.get("signal") or "N/A",
                )
            )
        lines.append("")

    if report.alerts:
        lines.append("## Alerts")
        for alert in report.alerts:
            label = ALERT_LABELS.get(alert["alert_type"], alert["alert_type"])
            reason = "; ".join(alert["reason"]) if alert["reason"] else "-"
            lines.append(
                f"- **{alert['ticker']}** — {label} (*{alert['confidence']}*): {reason}"
            )
        lines.append("")

    if report.dcf_rows:
        lines.append("## DCF Valuation (supplementary, not-from-canon)")
        lines.append("")
        lines.append(
            f"The DCF module ran for the top **{len(report.dcf_rows)}** "
            "tickers of this run (supplementary, not-from-canon — see "
            "`backend/valuation/README.md` for assumptions and limits)."
        )
        lines.append("")
        lines.append("| Ticker | Intrinsic | Price | MoS | Verdict |")
        lines.append("|--------|-----------|-------|-----|---------|")
        for item in report.dcf_rows:
            lines.append(
                "| {} | {} | {} | {} | {} |".format(
                    item.get("ticker", ""),
                    _fmt(item.get("intrinsic"), "dollar"),
                    _fmt(item.get("price"), "dollar"),
                    _fmt(item.get("mos"), "pct"),
                    item.get("verdict") or "N/A",
                )
            )
        for item in report.dcf_rows:
            verdict = (item.get("verdict") or "").upper()
            if verdict in ("INSUFFICIENT_DATA", "ERROR") and item.get("reason"):
                lines.append(
                    f"- *{item.get('ticker')}* {item.get('verdict')}: "
                    f"{item.get('reason')}"
                )
        lines.append("")
        lines.append(
            "⚠️ This section is NOT part of any book methodology. It is "
            "supplementary and clearly labeled not-from-canon."
        )
        lines.append("")

    if report.missing:
        lines.append("## Missing data")
        lines.append(",".join(report.missing))
        lines.append("")

    if report.price_notes:
        lines.append("## Price notes")
        for note in report.price_notes:
            lines.append(f"- {note}")
        lines.append("")

    if report.notes:
        lines.append("## Notes")
        for note in report.notes:
            lines.append(f"- {note}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_alerts(alerts: list[Alert]) -> list[str]:
    """Human-readable one-liners for the console."""
    lines: list[str] = []
    for alert in alerts:
        label = ALERT_LABELS.get(alert.alert_type, alert.alert_type)
        reason = "; ".join(alert.reason) if alert.reason else "-"
        lines.append(f"  {alert.ticker:<10} [{label}] ({alert.confidence}) {reason}")
    return lines
