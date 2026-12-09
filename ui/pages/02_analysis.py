"""Analysis — single-ticker deep dive with tabs, plus multi-ticker compare.

Reuses the ui_adapter views (methodologies + DCF) and the existing analytics
service for the raw metrics tab. No analysis logic lives here.
"""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import streamlit as st

from backend.services.demo_mode import DEMO_TICKERS, is_demo, is_demo_ticker
from backend.services.fdb_gateway import FdbGateway
from backend.services.financial_statement_parser import load_financial_statement
from backend.services.ticker_refresh_service import refresh_ticker
from backend.services.ui_adapter import (
    fmt_money_short,
    fmt_or_dash,
    render_narrative_preview,
    render_statement_preview,
    run_dcf,
    run_methodologies,
)
from backend.services.ui_format import abbreviate_number
from ui._shared import (
    _color_dataframe,
    dataframe_with_download,
    format_pct,
    metric_row,
    page_header,
    render_html,
    rows_to_csv,
)
from ui.services import (
    get_price_service,
    load_filing_sections,
    load_filings,
    load_financial_timeseries,
    load_fundamentals,
    load_historical_valuation,
    load_peer_dimensions,
    load_quote,
    load_scorecard,
    load_scorecard_charts,
)
from ui.theme import VERDICT_COLORS
from ui.theme import header as theme_header

DCF_DISCLAIMER = (
    "**not-from-canon** — the DCF is not part of any book methodology and "
    "does not compete with their verdicts. It is a valuation approximation, "
    "sensitive to WACC and growth assumptions."
)
MAX_MULTI_TICKERS = 8


@st.cache_data(ttl=3600, show_spinner=False)
def _load_narrative_cached(record_key: tuple, section_value: str) -> dict:
    """Cached narrative preview keyed by (record fields, section type).

    The demo fixture or the JSON parse cache is read on the first Load
    click; renders within the TTL reuse it. The view/section radios never
    trigger a load on their own (the Load button is the only fetch trigger).
    """
    from types import SimpleNamespace

    from backend.services.narrative_extractor import SectionType, load_narrative_section

    record = SimpleNamespace(**dict(record_key))
    return render_narrative_preview(
        record, SectionType(section_value), load_narrative_section
    )


@st.cache_data(ttl=3600, show_spinner=False)
def _load_financials_cached(ticker: str, fiscal_period: str, max_years: int):
    """Cached (view, insights, alerts, balance numeric, units) per ticker.

    One fact read feeds the tables, the T-format balance, the Summary panel
    and the sidebar alerts — no second source. Renders within the TTL reuse
    it; the data only changes on a SEC sync. Demo mode reads the pinned
    fixtures instead (its display strings are parsed back to numbers).
    """
    from backend.services.alert_service import AlertService, load_demo_alerts
    from backend.services.financial_insights_service import (
        FinancialInsightsService,
        load_demo_insights,
    )
    from backend.services.financials_view_service import (
        FinancialsViewService,
        derive_liabilities,
    )
    from ui.balance_sheet import (
        numeric_from_facts,
        numeric_from_normalized,
        numeric_from_view,
    )

    service = FinancialsViewService()
    if is_demo():
        view = service.build(ticker, fiscal_period, max_years)
        balance_numeric, balance_units = numeric_from_view(view) if view else ({}, {})
        return (
            view,
            load_demo_insights(ticker),
            load_demo_alerts(ticker),
            balance_numeric,
            balance_units,
        )
    facts = service.fetch_facts(ticker, fiscal_period, max_years)
    view = service.build(ticker, fiscal_period, max_years, facts=facts, abbreviate=True)
    if view is None or not facts:
        return view, None, None, {}, {}
    report = FinancialInsightsService(facts, ticker, view.company_name).build(
        abbreviate=True
    )
    alerts = AlertService(facts).build(
        ticker, view.company_name, fiscal_period, abbreviate=True
    )
    # The T view needs every balance line, so it reads the raw facts; add the
    # derived total-liabilities read-view facts here (same identity as FDB's
    # balance_effective) so the value is displayed and can be marked ``*``.
    balance_facts, _ = derive_liabilities(facts, set(view.years))
    balance_numeric, balance_units = numeric_from_facts(balance_facts, view.years)
    # Overlay the canonical balance fields from FDB 0.2.0's normalized view;
    # the raw facts remain the source for every non-canonical face line.
    normalized_facts = service.fetch_normalized_facts(ticker, fiscal_period)
    if normalized_facts:
        normalized_numeric, normalized_units = numeric_from_normalized(
            normalized_facts, view.years
        )
        for concept, values in normalized_numeric.items():
            balance_numeric.setdefault(concept, {}).update(values)
        for concept, unit in normalized_units.items():
            balance_units.setdefault(concept, unit)
    return view, report, alerts, balance_numeric, balance_units


def main() -> None:
    page_header(
        "Analysis",
        "Six book methodologies + DCF for one ticker; comma-separated list for a quick compare.",
    )
    ticker = st.text_input("Ticker", value="AAPL", max_chars=10, key="an_ticker")
    if is_demo():
        if ticker.strip() and not is_demo_ticker(ticker):
            st.warning(_demo_unsupported_message(ticker.strip().upper()))
        else:
            st.caption(
                f"Demo mode: available tickers are **{', '.join(DEMO_TICKERS)}**. "
                "Any other ticker will show an error."
            )
    multi = st.text_input(
        "Multi-ticker compare (comma-separated, optional)",
        placeholder="AAPL, MSFT, KO",
        key="an_multi",
    )
    if st.button("Analyze", type="primary"):
        names = [name.strip().upper() for name in multi.split(",") if name.strip()]
        st.session_state["an_mode"] = "multi" if names else "single"
        st.session_state["an_tickers"] = (
            names[:MAX_MULTI_TICKERS] if names else [ticker.upper().strip()]
        )
    mode = st.session_state.get("an_mode")
    names = st.session_state.get("an_tickers") or []
    if not mode or not names or not names[0]:
        st.info("Enter a ticker and press Analyze.")
        return
    if mode == "multi":
        if is_demo():
            supported = [name for name in names if is_demo_ticker(name)]
            dropped = [name for name in names if not is_demo_ticker(name)]
            if dropped:
                st.caption(
                    "Demo mode: ignoring tickers without fixtures: "
                    + ", ".join(dropped)
                )
            if not supported:
                st.warning(
                    "None of the requested tickers are in the demo bundle. "
                    f"Demo mode includes: {', '.join(DEMO_TICKERS)}. "
                    "To analyze other tickers, run the app without `VI_DEMO=1` "
                    "and with access to Financial-DataBase."
                )
                return
            names = supported
        for name in names:
            _render_compact(name)
    else:
        _render_single(names[0])


def _demo_unsupported_message(ticker: str) -> str:
    """Actionable guidance for a ticker outside the demo bundle."""
    return (
        f"Ticker `{ticker}` is not in the demo bundle. "
        f"Demo mode includes: {', '.join(DEMO_TICKERS)}. "
        "To analyze other tickers, run the app without `VI_DEMO=1` "
        "and with access to Financial-DataBase."
    )


def _render_missing_fundamentals(ticker: str) -> None:
    """Mode-aware guidance when a ticker has no fundamentals.

    Three distinct situations so the user always knows what to do:
    demo + unsupported ticker (list the bundle), demo + broken fixture
    (report the bug), production + no data (check Financial-DataBase).
    """
    if is_demo() and not is_demo_ticker(ticker):
        st.warning(_demo_unsupported_message(ticker))
    elif is_demo():
        st.error(
            f"Demo fixture for `{ticker}` exists but returned no data. "
            "This is a bug — please report it."
        )
    else:
        st.warning(
            f"No fundamentals found for `{ticker}`. "
            "Verify the ticker is listed on a supported exchange and "
            "that Financial-DataBase has data for it."
        )


def _render_single(ticker: str) -> None:
    rows = load_fundamentals(ticker)
    if not rows:
        _render_missing_fundamentals(ticker)
        return
    quote = load_quote(ticker)
    _price_header(ticker, rows, quote)
    _refresh_control(ticker)
    with st.spinner(f"Evaluating methodologies and DCF for {ticker}..."):
        view = run_methodologies(
            ticker,
            rows,
            quote["price"],
            quote["market_cap"],
            beta=quote.get("beta"),
        )
        dcf = run_dcf(ticker, rows, get_price_service())
    tabs = st.tabs(
        [
            "Overview",
            "Methodologies",
            "Scorecard",
            "Peers",
            "DCF",
            "Historical",
            "Filings",
            "Financials",
            "Expenses",
            "Evolution",
            "Raw",
        ]
    )
    with tabs[0]:
        _overview(rows, quote, view)
    with tabs[1]:
        _methodologies(ticker, view)
    with tabs[2]:
        _render_scorecard(ticker)
    with tabs[3]:
        _render_peers_tab(ticker)
    with tabs[4]:
        _dcf_panel(dcf)
    with tabs[5]:
        _historical(ticker)
    with tabs[6]:
        _filings(ticker)
    with tabs[7]:
        _financials(ticker)
    with tabs[8]:
        _expenses(ticker)
    with tabs[9]:
        _render_evolution_tab(ticker)
    with tabs[10]:
        _raw(ticker)


def _expenses(ticker: str) -> None:
    """XBRL-disclosed expense lines; missing lines are not estimated."""
    from backend.services.expense_service import ExpenseService

    try:
        report = ExpenseService().build(ticker)
    except Exception as exc:  # noqa: BLE001 — a tab must not blank the page
        st.warning(f"Could not read expense lines: {exc}")
        return
    if report is None:
        st.info("No expense facts stored for this company.")
        return

    def _money(value: float | None) -> str:
        if value is None:
            return "not disclosed"
        if abs(value) >= 1_000_000_000:
            return f"${value / 1_000_000_000:,.2f}B"
        if abs(value) >= 1_000_000:
            return f"${value / 1_000_000:,.1f}M"
        return f"${value:,.0f}"

    st.caption(
        f"FY{report.fiscal_year} · {report.currency}"
        + (f" → USD (FX {report.fx_rate:.4f})" if report.fx_rate else "")
    )
    if report.note:
        st.caption(report.note)
    if not report.applicable:
        st.info(report.note or "Not comparable for this company type.")
    st.dataframe(
        [
            {
                "Line item": line.label,
                "Value": _money(line.value) if line.is_disclosed else "not disclosed",
                "Source / status": line.source if line.is_disclosed else line.reason,
            }
            for line in report.lines
        ],
        width="stretch",
        hide_index=True,
    )
    st.caption(
        "XBRL has no universal 'electricity' or 'marketing' tag; missing lines "
        "are not estimated."
    )


def _filings(ticker: str) -> None:
    """Official SEC filings with EDGAR links (nothing is downloaded)."""
    records = load_filings(ticker)
    if not records:
        st.info(
            "No filings stored for this company yet. Sync it first "
            "(`python -m scripts.daily_workflow --refresh`) or try `--demo`."
        )
        return

    available_forms = sorted({record.form_type for record in records})
    available_years = sorted(
        {
            record.effective_fiscal_year
            for record in records
            if record.effective_fiscal_year
        },
        reverse=True,
    )
    preferred = [form for form in ("10-K", "10-Q") if form in available_forms]
    with st.form("filings_filters"):
        col1, col2, col3 = st.columns([2, 2, 2])
        with col1:
            forms = st.multiselect(
                "Form type", available_forms, default=preferred or available_forms[:2]
            )
        with col2:
            years = st.multiselect(
                "Fiscal year", available_years, default=available_years[:5]
            )
        with col3:
            include_amendments = st.checkbox("Include amendments", value=True)
            since = st.date_input("Since (optional)", value=None)
        st.form_submit_button("Apply filters")

    filtered = [
        record
        for record in records
        if (not forms or record.form_type in forms)
        and (not years or record.effective_fiscal_year in years)
        and (include_amendments or not record.is_amended)
        and (since is None or record.filing_date >= since)
    ]
    st.caption(
        f"{len(filtered)} filings match your filters (out of {len(records)} total)."
    )
    if not filtered:
        st.info(
            "No filings match your filters. Try widening the date range or "
            "including amendments."
        )
        return

    import pandas as pd

    frame = pd.DataFrame(
        [
            {
                "Form": record.form_type,
                "Filed": record.filing_date.isoformat(),
                "Period": (
                    record.period_of_report.isoformat()
                    if record.period_of_report
                    else "—"
                ),
                "FY": record.effective_fiscal_year,
                "Accession": record.accession_number,
                "Open on SEC": record.sec_url,
            }
            for record in filtered
        ]
    )
    event = st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Open on SEC": st.column_config.LinkColumn(
                "Open on SEC",
                help="Opens the filing in a new tab on sec.gov",
                validate="^https://www\\.sec\\.gov/.*",
                display_text="Open",
            )
        },
    )

    with st.expander("Extracted sections (FDB 0.6.0)", expanded=False):
        sections = load_filing_sections(ticker)
        if not sections:
            st.caption(
                "No extracted sections for this ticker yet. Run the FDB "
                "extraction (scripts.extract_filing_sections) first."
            )
        else:
            options = {
                f"{s['section_key']} · {s['form']} {s['filing_date']} "
                f"({s['char_count']:,} chars)": s
                for s in sections
            }
            choice = st.selectbox(
                "Section", list(options), key=f"filing_section_{ticker}"
            )
            section = options[choice]
            st.caption(
                f"Accession {section['accession_number']} · "
                f"sha256 {section['content_hash'][:16]}… · "
                f"parser {section['parser_name']}"
            )
            st.text_area(
                "Text",
                section["text_content"],
                height=360,
                disabled=True,
                key=f"filing_section_text_{ticker}",
            )

    selected = getattr(getattr(event, "selection", None), "rows", [])
    if selected:
        record = filtered[selected[0]]
        st.markdown(
            f"**{record.form_type} filed {record.filing_date.isoformat()} · "
            f"period "
            f"{record.period_of_report.isoformat() if record.period_of_report else '—'}**"
        )
        # A radio instead of st.segmented_control: same UX and it is
        # exercisable from AppTest (the selector never triggers a fetch).
        view = st.radio(
            "View",
            options=["Statements", "Narrative"],
            horizontal=True,
            key=f"filings_view_{ticker}",
        )
        col_load, col_clear = st.columns([1, 1])
        if view == "Statements":
            from backend.services.financial_statement_parser import StatementType

            labels = {
                "Balance Sheet": StatementType.BALANCE_SHEET,
                "Income": StatementType.INCOME_STATEMENT,
                "Cash Flow": StatementType.CASH_FLOW,
            }
            choice = st.radio(
                "Statement type",
                options=list(labels),
                horizontal=True,
                key=f"statement_type_{ticker}",
            )
            statement_type = labels[choice]
            if col_load.button("Load", key="filings_load_statement"):
                preview = render_statement_preview(
                    record, statement_type, load_financial_statement
                )
                if not preview["ok"]:
                    st.warning(preview["message"])
                    if preview["sec_url"]:
                        st.markdown(f"[Open it on SEC EDGAR]({preview['sec_url']})")
                else:
                    st.dataframe(
                        preview["table_rows"], hide_index=True, width="stretch"
                    )
                    st.caption(preview["caption"])
                    if preview["warnings"]:
                        st.caption(preview["warnings"][0])
        else:
            from backend.services.narrative_extractor import SectionType

            section_labels = {
                "Risk Factors": SectionType.RISK_FACTORS,
                "MD&A": SectionType.MD_A,
            }
            section_choice = st.radio(
                "Section",
                options=list(section_labels),
                horizontal=True,
                key=f"filings_section_{ticker}",
            )
            section_type = section_labels[section_choice]
            if col_load.button("Load", key="filings_load_section"):
                key = {
                    "ticker": ticker,
                    "cik": getattr(record, "cik", ""),
                    "accession_number": getattr(record, "accession_number", ""),
                    "primary_document": getattr(record, "primary_document", None),
                    "form_type": getattr(record, "form_type", ""),
                    "filing_date": getattr(record, "filing_date", None),
                    "period_of_report": getattr(record, "period_of_report", None),
                    "sec_url": getattr(record, "sec_url", None),
                }
                preview = _load_narrative_cached(
                    tuple(sorted(key.items())), section_type.value
                )
                if not preview["ok"]:
                    st.warning(preview["message"])
                    if preview["sec_url"]:
                        st.markdown(f"[Open it on SEC EDGAR]({preview['sec_url']})")
                else:
                    st.markdown(
                        f"**{preview['title']}** — {preview['word_count']:,} words · "
                        f"{preview['source_label']}"
                    )
                    if preview["word_count"] > 5000:
                        with st.expander("Show full section"):
                            st.markdown(preview["text"])
                    else:
                        st.markdown(preview["text"])
                    st.caption(
                        f"Source: SEC EDGAR · Section: {section_type.label} · "
                        f"Extraction: {preview['source']} · Cached locally"
                    )
                    ibr = next(
                        (
                            w
                            for w in preview["warnings"]
                            if "by reference" in w.lower() or "incorporat" in w.lower()
                        ),
                        None,
                    )
                    if ibr:
                        st.info(
                            f"{ibr} "
                            f"[Open the filing on SEC EDGAR]"
                            f"({preview['sec_url'] or '#'})"
                        )
                    elif preview["warnings"]:
                        st.caption(preview["warnings"][0])
        if col_clear.button("Clear cache", key="filings_clear_cache"):
            from backend.services.filing_fetcher import FilingFetcher

            removed = FilingFetcher().clear_cache()
            st.success(f"Cache cleared ({removed} files).")
    else:
        st.caption(
            "Select a row to preview its balance sheet, or click 'Open' to "
            "view the original on SEC EDGAR."
        )


def _render_compact(ticker: str) -> None:
    rows = load_fundamentals(ticker)
    if not rows:
        _render_missing_fundamentals(ticker)
        return
    quote = load_quote(ticker)
    view = run_methodologies(
        ticker,
        rows,
        quote["price"],
        quote["market_cap"],
        beta=quote.get("beta"),
    )
    st.markdown(f"**{ticker}** — Lynch category: {view.category or '—'}")
    st.dataframe(view.table, width="stretch", hide_index=True)


def _price_header(ticker: str, rows: list, quote: dict) -> None:
    """Pinned price/market-cap/sector header, visible across all tabs.

    The quote comes from the cached in-memory price service (never
    persisted); a missing price renders "—" without breaking the page.
    """
    price = quote.get("price")
    market_cap = quote.get("market_cap")
    sector = getattr(rows[0], "sector", None) if rows else None
    theme_header(ticker, sector or "")
    col1, col2, col3 = st.columns(3)
    col1.metric("Price", f"${price:,.2f}" if price is not None else "—")
    col2.metric(
        "Market Cap",
        abbreviate_number(market_cap) if market_cap is not None else "—",
    )
    col3.metric("Sector", sector or "—")
    st.divider()


def _refresh_control(ticker: str) -> None:
    """Refresh button and last facts timestamp (prices stay on-demand)."""
    if is_demo():
        return

    last_str = "unknown"
    gateway = None
    try:
        gateway = FdbGateway()
        resolved = gateway.resolve_company(ticker)
        if resolved is not None:
            company_id, _cik = resolved
            last = gateway.last_synced_at(company_id)
            if last is not None:
                last_str = last.strftime("%Y-%m-%d %H:%M")
    except Exception:  # noqa: BLE001 — a missing timestamp must not break the page
        last_str = "unknown"
    finally:
        if gateway is not None:
            try:
                gateway.close()
            except Exception:  # noqa: BLE001, S110
                pass

    col1, col2 = st.columns([3, 1])
    with col1:
        st.caption(
            f"Facts last updated: {last_str} · prices are fetched from Yahoo "
            "on-demand; not persisted to FDB."
        )
    with col2:
        if st.button("Refresh", key=f"refresh_{ticker}"):
            with st.spinner(f"Refreshing {ticker}..."):
                result = refresh_ticker(ticker, facts=True, prices=True)
            if result.facts_synced and result.prices_synced:
                st.success(f"Refreshed in {result.duration_seconds:.1f}s")
                st.cache_data.clear()
                st.rerun()
            else:
                errors = [
                    error
                    for error in (result.facts_error, result.prices_error)
                    if error
                ]
                st.error("Refresh failed: " + ("; ".join(errors) or "unknown error"))


def _overview(rows, quote: dict, view) -> None:
    latest = rows[0]
    metric_row(
        [
            ("Price", fmt_or_dash(quote["price"])),
            ("Market Cap", fmt_money_short(quote["market_cap"])),
            ("Sector", latest.sector or "—"),
            ("Lynch category", view.category or "—"),
        ]
    )
    st.caption(
        f"Latest fiscal year: FY{latest.fiscal_year} · "
        f"{len(rows)} years of fundamentals"
    )
    st.subheader("Disagreement summary")
    if view.agreement:
        st.info("All recorded methodologies agree on this company.")
    else:
        for line in view.family_lines:
            st.markdown(f"- {line}")
        if view.explanation:
            st.caption(view.explanation)
        if view.consensus:
            st.caption(view.consensus)
        for line in view.reason_lines:
            st.markdown(f"- {line}")


def _consensus_entry(ticker: str) -> None:
    """Compact consensus view for ``ticker`` (JSON read only, no recompute)."""
    from backend.services.consensus_service import ConsensusService

    service = ConsensusService()
    report = service.load_latest()
    if report is None:
        st.info(
            "No consensus report available. Run: "
            "`python -m scripts.compute_consensus_rankings --universe sp500`"
        )
        return
    entry = next(
        (
            company
            for company in report.companies
            if company.ticker.upper() == ticker.upper()
        ),
        None,
    )
    if entry is None:
        st.warning(
            f"`{ticker}` is not in the latest consensus "
            f"({report.universe}, {report.date})."
        )
        return

    cols = st.columns(4)
    cols[0].metric("BUYs", entry.buy_count)
    cols[1].metric("AVOIDs", entry.avoid_count)
    cols[2].metric("Score", entry.consensus_score)
    cols[3].metric("Category", entry.lynch_category or "—")

    st.markdown("**Verdicts per methodology**")
    rows = [
        {"Methodology": methodology, "Verdict": verdict}
        for methodology, verdict in entry.verdicts.items()
    ]
    st.dataframe(rows, hide_index=True)
    if entry.price is not None:
        st.caption(f"Price at computation: ${entry.price:,.2f}")


def _methodologies(ticker: str, view) -> None:
    with st.expander("Consensus entry", expanded=False):
        _consensus_entry(ticker)
    st.dataframe(
        _color_dataframe(
            view.table, {"Verdict": VERDICT_COLORS, "Tier": VERDICT_COLORS}
        ),
        width="stretch",
        hide_index=True,
    )
    for detail in view.details:
        title = f"{detail['methodology']} — {detail['verdict']} ({detail['family']})"
        with st.expander(title):
            metric_row(
                [
                    ("Verdict", detail["verdict"]),
                    ("Tier", detail.get("tier") or "—"),
                    ("Score", fmt_or_dash(detail["score"])),
                    ("Confidence", detail["confidence"]),
                ]
            )
            if detail.get("category"):
                st.caption(f"Lynch category: {detail['category']}")
            outcomes = detail.get("rule_outcomes") or {}
            if outcomes:
                st.dataframe(
                    [
                        {"Rule": rule_id, "Outcome": outcome}
                        for rule_id, outcome in outcomes.items()
                    ],
                    width="stretch",
                    hide_index=True,
                )
            metrics = {
                key: value
                for key, value in (detail.get("metrics") or {}).items()
                if key != "rule_outcomes"
            }
            if metrics:
                st.dataframe(
                    [
                        {
                            "Metric": key,
                            "Value": (
                                "—"
                                if value is None
                                else str(value)
                                if not isinstance(value, (int, float))
                                or isinstance(value, bool)
                                else f"{value:,.2f}"
                            ),
                        }
                        for key, value in metrics.items()
                    ],
                    width="stretch",
                    hide_index=True,
                )
            for reason in detail.get("reasons") or []:
                st.markdown(f"- {reason}")
            for flag in detail.get("red_flags") or []:
                st.markdown(f"- **{flag}**")


#: Per-rule glyph (PASS / WATCH / FAIL / INSUFFICIENT) — mirrors the CLI.
_SCORECARD_STATUS_MARK = {
    "PASS": "✓",
    "WATCH": "⚠",
    "FAIL": "✗",
    "INSUFFICIENT": "·",
    "N/A": "—",
}


def _render_scorecard(ticker: str) -> None:
    """The six-dimension scorecard: radar, cards, charts and rule tables.

    Presentation only: everything shown comes from ``ScorecardService`` and
    ``ScorecardChartService`` verbatim. The tab never recomputes a financial
    figure, and a missing price or an unapplicable rule degrades instead of
    crashing the page.
    """
    try:
        card = load_scorecard(ticker, "FY")
    except Exception as exc:  # noqa: BLE001 — report, never leak a traceback
        st.error(f"Could not build the scorecard for {ticker}: {exc}")
        return
    if card is None:
        _render_missing_fundamentals(ticker)
        return

    _scorecard_header(card)
    st.caption("Based on the current fundamentals · FY data")
    if card.get("period") != "FY":
        st.caption("Quarterly data not available for all rules.")

    dimensions = card["dimensions"]
    dimension_labels = [dimension["label"] for dimension in dimensions]
    visible = set(_scorecard_radar_filter(dimension_labels))
    focus = _scorecard_focus(dimensions, ticker)
    _scorecard_radar(
        [dimension for dimension in dimensions if dimension["label"] in visible],
        total=len(dimensions),
    )

    for start in range(0, len(dimensions), 2):
        columns = st.columns(2)
        for column, dimension in zip(columns, dimensions[start : start + 2]):
            with column:
                _scorecard_dimension(dimension, expanded=focus == dimension["label"])

    _scorecard_charts(ticker, card)

    if card["disagreements"]:
        st.warning("\n".join(f"- {item}" for item in card["disagreements"]))
        st.caption(
            "These dimensions point in different directions; read them "
            "together, not as an average."
        )

    if card["overall"] in ("Strong", "Mixed") and any(
        dimension["evaluable_rules"] < 3 for dimension in dimensions
    ):
        st.info(
            "Some rules do not apply to this company type. See each dimension "
            "for coverage details."
        )

    _scorecard_download(card, ticker)
    st.caption("Data: Financial-DataBase · FY · Prices not persisted")


def _scorecard_focus(dimensions: list[dict], ticker: str) -> str | None:
    """Picker that opens one dimension's rules (radar axis-click fallback).

    Streamlit's ``on_select`` axis-click is deliberately not wired yet; the
    documented fallback is this selector.
    """
    labels = [dimension["label"] for dimension in dimensions]
    choice = st.selectbox(
        "Focus a dimension (opens its rules)",
        ["—", *labels],
        key=f"scorecard_focus_{ticker}",
    )
    return None if choice == "—" else choice


#: Radar dimension filter (approved design option B): one global
#: ``session_state`` key — shared across tickers — and a hard floor: at the
#: floor the checked boxes render ``disabled``, so the uncheck is refused at
#: the source instead of silently reverted after the click.
_DIMENSIONS_FILTER_KEY = "scorecard_radar_filter"
_DIMENSIONS_MIN_VISIBLE = 3
#: Checkbox grid rows (six dimensions → two rows of three: wide tap targets).
_RADAR_FILTER_ROW = 3


def _radar_filter_widget_key(label: str) -> str:
    """Explicit ``st.checkbox`` key for one dimension label."""
    return f"scorecard_radar_dim_{label}"


def _scorecard_radar_filter(all_dimensions: list[str]) -> list[str]:
    """Checkbox grid choosing which dimensions the radar draws.

    Presentation only: the dimension cards below always show all six. The
    selection lives in one global ``session_state`` key, so it survives
    ticker switches and reruns; the default is every dimension shown, which
    renders the exact pre-filter radar. ``_DIMENSIONS_MIN_VISIBLE`` is
    enforced natively — once only the minimum remain, their checkboxes are
    rendered ``disabled``. Returns the visible labels in the canonical
    dimension order.
    """
    if _DIMENSIONS_FILTER_KEY not in st.session_state:
        st.session_state[_DIMENSIONS_FILTER_KEY] = list(all_dimensions)

    def _commit_widget_states() -> None:
        # ``on_change`` runs before the rerun a click triggers: by then the
        # widget values in session_state already hold the user's choice.
        previous = set(st.session_state.get(_DIMENSIONS_FILTER_KEY, all_dimensions))
        st.session_state[_DIMENSIONS_FILTER_KEY] = [
            label
            for label in all_dimensions
            if st.session_state.get(
                _radar_filter_widget_key(label),
                label in previous,
            )
        ]

    visible_set = set(st.session_state[_DIMENSIONS_FILTER_KEY]) & set(all_dimensions)
    visible = [
        label for label in all_dimensions if label in visible_set
    ]  # canonical order, unknown labels dropped

    st.markdown("**Dimensions shown on radar**")
    for start in range(0, len(all_dimensions), _RADAR_FILTER_ROW):
        row = all_dimensions[start : start + _RADAR_FILTER_ROW]
        columns = st.columns(len(row))
        for column, label in zip(columns, row, strict=True):
            with column:
                checked = label in visible_set
                widget_key = _radar_filter_widget_key(label)
                # The global key wins over any stale widget state, so a
                # programmatic selection and the checkboxes never diverge.
                st.session_state[widget_key] = checked
                st.checkbox(
                    label,
                    key=widget_key,
                    disabled=checked and len(visible_set) <= _DIMENSIONS_MIN_VISIBLE,
                    on_change=_commit_widget_states,
                )
    return visible


def _scorecard_radar(dimensions: list[dict], *, total: int | None = None) -> None:
    """The radar over ``dimensions`` (a filter subset) plus a text fallback.

    ``total`` is how many dimensions the scorecard holds: when the filter
    hides any, one caption states "N of M dimensions shown" joined with the
    unscored-axis note — which only ever lists axes still visible.
    """
    from ui.charts import radar_data, radar_figure, radar_missing

    labels, radii = radar_data(dimensions)
    try:
        figure = radar_figure(dimensions)
    except Exception:  # noqa: BLE001 — plotly missing/old: fall back, never crash
        figure = None
    if figure is None:
        st.caption("Radar unavailable — showing the dimension scores instead.")
        import pandas as pd

        st.bar_chart(
            pd.DataFrame({"Dimension": labels, "Score": radii}),
            x="Dimension",
            y="Score",
        )
    else:
        st.plotly_chart(figure, config={"displayModeBar": False})
    captions = []
    if total is not None and len(dimensions) < total:
        captions.append(f"{len(dimensions)} of {total} dimensions shown")
    missing = radar_missing(labels, radii)
    if missing:
        captions.append("Not scored (insufficient data): " + ", ".join(missing))
    if captions:
        st.caption(" · ".join(captions))


def _scorecard_charts(ticker: str, card: dict) -> None:
    """The four history charts (revenue/income, margins, returns, DCF/price),
    plus the peer P/E comparison when the artifact covers this company."""
    try:
        payload = load_scorecard_charts(ticker)
    except Exception:  # noqa: BLE001 — charts are additive; never break the tab
        payload = None
    st.markdown("##### Charts")
    if not payload or not payload.get("years"):
        st.caption("No fundamentals history to chart yet.")
        return
    from ui.charts import (
        margin_figure,
        returns_figure,
        revenue_income_figure,
        value_vs_price_figure,
    )

    panels = [
        ("Revenue & net income", revenue_income_figure, "not enough data"),
        ("Margins", margin_figure, "not enough data"),
        ("ROE & ROIC", returns_figure, "not enough data"),
        ("DCF value vs price", value_vs_price_figure, "price unavailable"),
    ]
    columns = st.columns(2)
    for index, (title, builder, empty) in enumerate(panels):
        with columns[index % 2]:
            st.markdown(f"**{title}**")
            try:
                figure = builder(payload)
            except Exception:  # noqa: BLE001 — one bad chart must not blank the tab
                figure = None
            if figure is None:
                st.caption(empty)
            else:
                st.plotly_chart(figure, config={"displayModeBar": False})
    _scorecard_peer_chart(card)


def _scorecard_peer_chart(card: dict) -> None:
    """P/E next to the peer median, only when the artifact covers the company."""
    from ui.charts import peer_pe_figure

    try:
        figure = peer_pe_figure(card)
    except Exception:  # noqa: BLE001 — peers are additive; never break the tab
        figure = None
    if figure is None:
        return
    st.markdown("**P/E vs peer median**")
    st.plotly_chart(figure, config={"displayModeBar": False})


def _scorecard_download(card: dict, ticker: str) -> None:
    """Offer the frozen payload: JSON (the raw contract) and Markdown (a report).

    Both are built from the same ``to_dict()`` payload, so the download can
    never disagree with what the tab renders.
    """
    import json

    from backend.services.scorecard_export import scorecard_to_markdown

    json_column, markdown_column = st.columns(2)
    with json_column:
        st.download_button(
            "Download scorecard JSON",
            data=json.dumps(card, indent=2),
            file_name=f"{ticker.lower()}_scorecard.json",
            mime="application/json",
            key=f"scorecard_download_{ticker}",
        )
    with markdown_column:
        st.download_button(
            "Download scorecard Markdown",
            data=scorecard_to_markdown(card),
            file_name=f"scorecard_{ticker}.md",
            mime="text/markdown",
            key=f"scorecard_download_md_{ticker}",
        )


def _scorecard_header(card: dict) -> None:
    """Company identity, live price, overall label and data-quality badge.

    The overall verdict is the one chrome "big number" spotlight (pulsing
    via CSS, used nowhere else).
    """
    st.markdown(f"**{card['ticker']} · {card['company']}**")
    card_flags = card.get("overall_flags") or []
    if card_flags:
        classes = {
            "bank": " vi-chip-bank",
            "mixed_currency": " vi-chip-mixed",
        }
        chips = " ".join(
            f'<span class="vi-chip{classes.get(flag, "")}">[{flag.upper()}]</span>'
            for flag in card_flags
        )
        render_html(chips)
        mixed_note = next(
            (
                note
                for note in (card.get("notes") or [])
                if note.startswith("Mixed currency:")
            ),
            None,
        )
        if mixed_note:
            st.caption(mixed_note)
    price = card.get("price")
    left, spot = st.columns([3, 1])
    with left:
        col1, col2 = st.columns(2)
        col1.metric("Price", f"${price:,.2f}" if price is not None else "—")
        col2.metric("Data quality", card["data_quality"])
        sector = card.get("sector") or "—"
        industry = card.get("industry") or "—"
        st.caption(f"{sector} · {industry}")
    with spot:
        render_html(f'<div class="vi-big-number">{card["overall"]}</div>')
        st.caption("Overall")
    _scorecard_peer_caption(card)


def _scorecard_peer_caption(card: dict) -> None:
    """The peer group the weekly artifact resolved, or how to produce one."""
    for dimension in card.get("dimensions") or []:
        group = dimension.get("peer_group")
        if not group:
            continue
        size = dimension.get("peer_group_size")
        level = dimension.get("peer_group_level") or "industry"
        size_text = f"{size} companies" if size else "size unknown"
        st.caption(f"Peer group: {group} ({size_text}, {level}) · source: FDB")
        return
    st.caption("Peer group: not available (run scripts/build_peer_stats.py)")


def _scorecard_dimension(dimension: dict, expanded: bool = False) -> None:
    """One dimension card: score, verdict, summary and the rule table."""
    score = dimension["score"]
    score_text = "—" if score is None else f"{score}/10"
    with st.container(border=True):
        left, right = st.columns([3, 2])
        left.markdown(f"### {dimension['label']}")
        right.markdown(f"## {score_text}")
        st.markdown(f"**{dimension['verdict']}** · {dimension['trend']}")
        st.caption(f"{dimension['confidence']} confidence · {dimension['summary']}")
        with st.expander("Rules", expanded=expanded):
            st.dataframe(
                _scorecard_rule_rows(dimension["rules"]),
                width="stretch",
                hide_index=True,
            )


def _scorecard_rule_rows(rules: list[dict]) -> list[dict]:
    """Flatten the frozen rules into plain rows for ``st.dataframe``.

    Peer columns appear only for dimensions the artifact actually covers
    (at least one rule with a peer percentile); otherwise the table keeps its
    historical shape. A rule the artifact does not measure shows a dash
    rather than a zero.
    """
    show_peers = any(rule.get("peer_percentile") is not None for rule in rules)
    rows = []
    for rule in rules:
        mark = _SCORECARD_STATUS_MARK.get(rule["status"], "·")
        row = {
            "Status": f"{mark} {rule['status']}",
            "Rule": rule["label"],
            "Value": rule["value"],
        }
        if show_peers:
            percentile = rule.get("peer_percentile")
            row["Peer median"] = rule.get("peer_median") or "—"
            row["Peer pct"] = (
                f"{percentile * 100:.0f}%" if percentile is not None else "—"
            )
        row.update(
            {
                "Threshold": rule["threshold"],
                "Why": rule["reason"],
                "Source": rule.get("source_methodology") or "analytics",
            }
        )
        rows.append(row)
    return rows


def _dcf_panel(dcf) -> None:
    render_html('<span class="vi-chip">not-from-canon</span>')
    st.caption(DCF_DISCLAIMER.replace("**not-from-canon** — ", ""))
    st.caption(f"Variant: **{dcf.variant_label}**")
    if dcf.is_insufficient:
        reason = getattr(dcf, "reason", None)
        st.metric(
            "Verdict",
            f"INSUFFICIENT_DATA — {reason}" if reason else "INSUFFICIENT_DATA",
        )
        for reason in dcf.reasons:
            st.markdown(f"- {reason}")
        if dcf.missing_inputs:
            st.caption("Missing: " + ", ".join(dcf.missing_inputs))
        return
    metric_row(
        [
            ("Intrinsic value", fmt_or_dash(dcf.intrinsic_value_per_share)),
            ("Current price", fmt_or_dash(dcf.current_price)),
            ("Margin of safety", format_pct(dcf.margin_of_safety)),
            ("Verdict", dcf.verdict),
        ]
    )
    with st.expander("Assumptions"):
        st.markdown(
            f"- {dcf.discount_label}: {format_pct(dcf.discount_rate)}\n"
            f"- {dcf.base_text}: {fmt_or_dash(dcf.base_value)}\n"
            f"- Growth years 1-5: {format_pct(dcf.growth_1_5)}\n"
            f"- Growth years 6-10: {format_pct(dcf.growth_6_10)}\n"
            f"- Terminal growth: {format_pct(dcf.terminal_growth)}"
        )
    if dcf.sensitivity_rows:
        st.markdown("**Sensitivity (intrinsic value per share)**")
        st.dataframe(dcf.sensitivity_rows, width="stretch", hide_index=True)
    with st.expander("Notes"):
        for reason in dcf.reasons:
            st.markdown(f"- {reason}")


def _historical(ticker: str) -> None:
    data = load_historical_valuation(ticker)
    if not data:
        st.info("No historical valuation data for this ticker.")
        return
    all_pe_rows = [
        {"Fiscal year": row["fiscal_year"], "P/E": row["pe_ratio"]}
        for row in sorted(data, key=lambda r: r["fiscal_year"])
        if row.get("pe_ratio") is not None
    ]
    from ui.charts import split_pe_outliers

    pe_rows, hidden_pe = split_pe_outliers(all_pe_rows)
    fcf_rows = [
        {
            "Fiscal year": row["fiscal_year"],
            "FCF Yield %": (row["fcf_yield"] or 0.0) * 100.0,
        }
        for row in sorted(data, key=lambda r: r["fiscal_year"])
        if row.get("fcf_yield") is not None
    ]
    if not pe_rows and not fcf_rows and hidden_pe == 0:
        st.info("Not enough historical prices for the chart.")
        return
    col1, col2 = st.columns(2)
    with col1:
        if pe_rows:
            st.caption("P/E by fiscal year")
            st.line_chart(pe_rows, x="Fiscal year", y="P/E")
        if hidden_pe:
            st.caption(
                f"{hidden_pe} outlier year(s) hidden (|P/E| > 100); "
                "see the table/JSON for exact values."
            )
    with col2:
        if fcf_rows:
            st.caption("FCF yield by fiscal year (%)")
            st.line_chart(fcf_rows, x="Fiscal year", y="FCF Yield %")


def _render_peers_tab(ticker: str) -> None:
    """Radar and matrix of the six dimensions: ticker vs same-sector peers."""
    from ui.charts import peer_dimension_rows, peer_radar_figure

    data = load_peer_dimensions(ticker)
    st.caption("Peer comparison · same sector · source: Financial-DataBase (SEC EDGAR)")
    if len(data) < 2:
        st.caption("No scored peers available for this sector yet.")
        return
    figure = peer_radar_figure(data)
    if figure is not None:
        st.plotly_chart(figure, width="stretch")
    st.dataframe(peer_dimension_rows(data), width="stretch", hide_index=True)
    st.caption("N/A dimensions are gaps, not zeros.")


def _render_evolution_tab(ticker: str) -> None:
    """10-year evolution of the eight canonical core_financials fields."""
    from ui.charts import evolution_figures, evolution_has_history

    data = load_financial_timeseries(ticker)
    st.caption("10-year evolution · source: Financial-DataBase (SEC EDGAR)")
    if not data or not evolution_has_history(data):
        st.caption("insufficient history")
        return
    figures = evolution_figures(data)
    columns = st.columns(2)
    for index, figure in enumerate(figures):
        with columns[index % 2]:
            st.plotly_chart(figure, width="stretch")


def _financials(ticker: str) -> None:
    """Every FDB fact for the company: one row per concept, one column/year."""
    from backend.services.financials_view_service import filter_rows
    from ui.balance_sheet import default_year_index, render_balance_sheet
    from ui.financial_table import financial_table, financial_table_rows

    st.caption(
        "Fiscal data from Financial-DataBase — every fact stored for the "
        "company (all XBRL concepts), not just the mapped fields."
    )
    col1, col2 = st.columns([2, 2])
    with col1:
        period = st.radio(
            "Fiscal period",
            ["FY", "Q1", "Q2", "Q3", "Q4"],
            horizontal=True,
            key=f"financials_period_{ticker}",
        )
    with col2:
        max_years = int(
            st.number_input(
                "Show last N years",
                min_value=1,
                max_value=20,
                value=10,
                step=1,
                key=f"financials_years_{ticker}",
            )
        )

    (
        view,
        report,
        alerts,
        balance_numeric,
        balance_units,
    ) = _load_financials_cached(ticker, period, max_years)
    if view is None:
        st.info(
            "No financial facts stored for this company (or the demo fixture "
            "does not cover this period)."
        )
        return

    all_rows = view.balance_sheet + view.income_statement + view.cash_flow + view.other
    units = sorted({row.unit for row in all_rows if row.unit})
    col3, col4 = st.columns([2, 3])
    with col3:
        selected_units = set(
            st.multiselect(
                "Unit",
                units,
                default=units,
                key=f"financials_units_{ticker}",
            )
        )
    with col4:
        query = st.text_input(
            "Search concepts",
            placeholder="e.g. cash, revenue, NetIncomeLoss",
            key=f"financials_search_{ticker}",
        )

    st.caption(
        f"{len(all_rows)} concepts across {len(view.years)} years · "
        f"{view.unmatched_count} in Other"
    )
    for warning in view.extraction_warnings:
        st.caption(warning)

    if report is not None:
        from backend.services.financial_insights_service import insight_rows

        with st.expander("Summary", expanded=True):
            dataframe_with_download(
                insight_rows(report),
                f"{ticker}_insights.csv",
                f"financials_insights_{ticker}",
            )
        st.caption(
            f"Computed from Financial-DataBase facts · {view.fiscal_period} "
            f"data · Last {len(view.years)} years"
        )

    buckets = [
        ("Balance Sheet", view.balance_sheet),
        ("Income Statement", view.income_statement),
        ("Cash Flow", view.cash_flow),
        ("Other", view.other),
    ]
    sub_tabs = st.tabs([label for label, _ in buckets])
    for sub_tab, (label, bucket) in zip(sub_tabs, buckets):
        with sub_tab:
            rows = filter_rows(bucket, query=query, units=selected_units)
            filename = f"{ticker}_{label.lower().replace(' ', '_')}.csv"
            download_key = f"financials_{label}_{ticker}"
            if label == "Balance Sheet" and balance_numeric:
                # Classic T view by default; the flat table stays one click away.
                view_mode = st.radio(
                    "View",
                    ["T-view", "Table view"],
                    horizontal=True,
                    key=f"financials_bs_mode_{ticker}",
                )
                if view_mode == "T-view":
                    year = st.selectbox(
                        "Fiscal year",
                        view.years,
                        index=default_year_index(view.years, balance_numeric),
                        key=f"financials_bs_year_{ticker}",
                    )
                    render_balance_sheet(
                        balance_numeric,
                        balance_units,
                        view.years,
                        year,
                        ticker=ticker,
                        source=(
                            "demo fixture (Financial-DataBase)"
                            if is_demo()
                            else "Financial-DataBase (SEC EDGAR)"
                        ),
                        derived_liabilities=set(view.derived_liability_years),
                    )
                    if rows:
                        st.download_button(
                            "Download CSV",
                            data=rows_to_csv(
                                financial_table_rows(rows, view.years)
                            ).encode("utf-8"),
                            file_name=filename,
                            mime="text/csv",
                            key=download_key,
                        )
                    continue
            financial_table(rows, view.years, filename, download_key)
    st.caption(
        "Source: Financial-DataBase (SEC EDGAR) · Fiscal period: "
        f"{view.fiscal_period} · Values preserve the original filing format."
    )
    # Deterministic alerts (same facts as the tables/insights) in the sidebar,
    # always visible while the user browses the Financials tab.
    _alerts_sidebar(alerts)


def _alerts_sidebar(alerts) -> None:
    """Render the alerts report in the sidebar (no custom HTML/CSS)."""
    with st.sidebar.expander("Alerts", expanded=True):
        if alerts is None:
            st.caption("No alerts available for this company.")
            return
        if not alerts.alerts:
            st.success("No alerts.")
        for alert in alerts.alerts:
            evidence = " · ".join(
                f"{key}: {value}" for key, value in alert.evidence.items()
            )
            body = f"{alert.title}\n\n{alert.message}"
            if evidence:
                body += f"\n\n{evidence}"
            if alert.severity == "CRITICAL":
                st.error(f"🔴 CRITICAL — {body}")
            elif alert.severity == "WARNING":
                st.warning(f"🟠 WARNING — {body}")
            else:
                st.info(f"🔵 INFO — {body}")
        if alerts.rules_skipped:
            st.caption(f"{alerts.rules_skipped} rules skipped (insufficient data).")


def _raw(ticker: str) -> None:
    from ui.services import get_analysis_service

    try:
        result = get_analysis_service().analyze(ticker)
    except Exception as exc:  # noqa: BLE001 — analytics failure must not crash the page
        st.error(f"Metrics analysis failed: {exc}")
        return
    if not result:
        st.info("No analytics metrics for this ticker.")
        return
    rows = [
        {
            "Metric": key,
            "Value": _format_metric(value),
        }
        for key, value in sorted(result.items())
        if not isinstance(value, (dict, list))
    ]
    dataframe_with_download(rows, f"{ticker}_metrics.csv", f"raw_{ticker}")


def _format_metric(value) -> str:
    """Metrics tables are string columns: Arrow must never guess types."""
    if value is None:
        return "—"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    return f"{value:,.2f}"


main()
