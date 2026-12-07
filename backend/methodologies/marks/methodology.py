"""``marks`` — Howard Marks' measurable rules (*The Most Important Thing*).

Marks is a qualitative investor: cycles, risk control, second-level
thinking. This methodology implements only the **measurable subset** (like
Fisher's quantitative subset) and says so in every result's sources:

- valuation (DCF margin of safety, own-history P/E, P/B, earnings yield),
- quality (ROIC, five-year FCF, margin stability, revenue growth),
- risk control (leverage, coverage, dilution),
- cycle position (company-level approximations only).

v2.0.0 turns the four original rules into a weighted framework: the existing
rules keep their PASS/FAIL outcomes and are combined with 13 deep checks
(:mod:`backend.methodologies.marks.deep_checks`) using the v0.26/v0.27
aggregation (BUY >= 0.85, WATCH >= 0.70, HOLD >= 0.50, > 30% missing weight
=> INSUFFICIENT_DATA). Extreme leverage (> 4x net debt/EBITDA) remains a hard
AVOID gate: survival comes before the score.

**Source caveat.** *The Most Important Thing* (2011) was **not available on
this machine** (``docs/books_notes/the-most-important-thing.md``). Every rule
is a public-knowledge reconstruction labelled ``page="public knowledge"``;
no page-level fidelity is claimed.

Financials abstain (the shared company-type guard): leverage and EV/EBIT do
not mean the same thing for banks.
"""

from __future__ import annotations

import statistics
from typing import Any

from backend.methodologies.base import (
    FINANCIAL_NA_REASON,
    Confidence,
    Methodology,
    MethodologyResult,
    Verdict,
)
from backend.methodologies.common.company_type import (
    financial_na_reason,
    is_financial,
)
from backend.methodologies.common.ratio_guards import (
    is_meaningful_ev_ebit,
    is_meaningful_fcf_yield,
)
from backend.methodologies.common.weighted import (
    WeightedResult,
    weighted_verdict,
)
from backend.methodologies.marks.deep_checks import (
    CHECKS as DEEP_CHECKS,
)
from backend.methodologies.marks.deep_checks import (
    run_checks as run_deep_checks,
)
from backend.methodologies.marks.rules import (
    ALL_RULES,
    RULE_1_CYCLE,
    RULE_2_RESILIENCE,
    RULE_3_MARGIN_OF_SAFETY,
    RULE_4_QUALITY,
)

#: Minimum years of history for a cycle reading.
MIN_HISTORY_YEARS = 3

#: Rule 2 thresholds.
MAX_NET_DEBT_TO_EBITDA = 2.5
MIN_INTEREST_COVERAGE = 4.0
#: Above this, the balance sheet is the risk -> automatic AVOID.
DANGER_NET_DEBT_TO_EBITDA = 4.0
#: Rule 3 thresholds.
MIN_FCF_YIELD = 0.04
MAX_EV_EBIT = 12.0
#: Rule 4 thresholds.
MIN_AVG_ROIC = 0.10
MIN_POSITIVE_ROIC_YEARS = 4
#: Cycle reading thresholds (percentage points vs the company's own mean).
PEAK_TREND_GAP_PP = 3.0
TROUGH_TREND_GAP_PP = -3.0

#: Weight of each original rule in the weighted verdict. Resilience, margin of
#: safety and quality are critical; the cycle reading is a modifier.
_LEGACY_WEIGHTS = {
    RULE_1_CYCLE.id: 1,
    RULE_2_RESILIENCE.id: 2,
    RULE_3_MARGIN_OF_SAFETY.id: 2,
    RULE_4_QUALITY.id: 2,
}
_RULE_NAMES = {rule.id: rule.name for rule in ALL_RULES}


def _operating_margin(row: Any) -> float | None:
    revenue = getattr(row, "revenue", None)
    operating = getattr(row, "operating_income", None)
    if revenue is None or operating is None or revenue == 0:
        return None
    return operating / revenue


def _roic(row: Any) -> float | None:
    """EBIT / (total debt + equity - cash); None when inputs are missing."""
    ebit = getattr(row, "ebit", None)
    debt = getattr(row, "total_debt", None)
    equity = getattr(row, "stockholders_equity", None)
    cash = getattr(row, "cash_and_equivalents", None)
    if ebit is None or debt is None or equity is None:
        return None
    invested = debt + equity - (cash or 0.0)
    if invested <= 0:
        return None
    return ebit / invested


def _net_debt_to_ebitda(row: Any) -> float | None:
    ebitda = getattr(row, "ebitda", None)
    debt = getattr(row, "total_debt", None)
    cash = getattr(row, "cash_and_equivalents", None)
    if ebitda is None or ebitda <= 0 or debt is None:
        return None
    return (debt - (cash or 0.0)) / ebitda


def _interest_coverage(row: Any) -> float | None:
    ebit = getattr(row, "ebit", None)
    interest = getattr(row, "interest_expense", None)
    if ebit is None or interest is None or interest <= 0:
        return None
    return ebit / interest


def _free_cash_flow(row: Any) -> float | None:
    direct = getattr(row, "free_cash_flow", None)
    if direct is not None:
        return direct
    ocf = getattr(row, "operating_cash_flow", None)
    capex = getattr(row, "capital_expenditure", None)
    if ocf is None or capex is None:
        return None
    return ocf - abs(capex)


def _enterprise_value(row: Any, market_cap: float | None) -> float | None:
    if market_cap is None or market_cap <= 0:
        return None
    debt = getattr(row, "total_debt", None) or 0.0
    cash = getattr(row, "cash_and_equivalents", None) or 0.0
    return market_cap + debt - cash


def _cycle_reading(rows: list[Any], metric: Any) -> tuple[float | None, float | None]:
    """(current, historical mean excluding the current year) for a metric."""
    values = [metric(row) for row in rows]
    current = values[0] if values else None
    prior = [value for value in values[1:] if value is not None]
    if current is None or not prior:
        return current, None
    return current, statistics.fmean(prior)


class MarksMethodology(Methodology):
    """Marks' measurable subset: cycles, resilience, value, quality."""

    name = "marks"
    version = "2.0.0"
    family = "CYCLE_AWARE_VALUE"

    # ------------------------------------------------------------------
    def evaluate(
        self, ticker: str, fundamentals: Any, prices: Any
    ) -> MethodologyResult:
        rows = [row for row in (fundamentals or []) if row is not None]
        latest = rows[0] if rows else None

        if is_financial(latest, getattr(latest, "sector", None)):
            na_reason = financial_na_reason(
                latest, rows, getattr(latest, "sector", None), ticker
            )
            return self._insufficient(
                ticker,
                (
                    "Marks' measurable rules do not apply to financial "
                    "companies: leverage, coverage and EV/EBIT do not mean "
                    "the same thing for banks and insurers."
                ),
                verdict=Verdict.NOT_APPLICABLE,
                na_reason=na_reason,
            )
        if latest is None or len(rows) < MIN_HISTORY_YEARS:
            return self._insufficient(
                ticker,
                (
                    "Marks' cycle framework needs history: at least "
                    f"{MIN_HISTORY_YEARS} fiscal years are required."
                ),
            )

        market_cap = None
        getter = getattr(prices, "get_market_cap", None)
        if callable(getter):
            try:
                market_cap = getter(ticker)
            except Exception:  # noqa: BLE001 — a missing quote is not an error
                market_cap = None
        price = self._current_price(ticker, prices)
        dcf = self._dcf(ticker, rows, prices, price)

        # ---- metrics -------------------------------------------------
        margin, margin_mean = _cycle_reading(rows, _operating_margin)
        roic, roic_mean = _cycle_reading(rows, _roic)
        net_debt_ebitda = _net_debt_to_ebitda(latest)
        coverage = _interest_coverage(latest)
        fcf = _free_cash_flow(latest)
        fcf_yield = (
            fcf / float(market_cap)
            if fcf is not None and market_cap is not None
            else None
        )
        ev = _enterprise_value(latest, market_cap)
        ev_ebit = (
            ev / latest.ebit
            if ev is not None and getattr(latest, "ebit", None) not in (None, 0)
            else None
        )
        roic_history = [
            value for value in (_roic(row) for row in rows[:5]) if value is not None
        ]
        avg_roic = statistics.fmean(roic_history) if roic_history else None
        positive_roic_years = sum(1 for value in roic_history if value > 0)

        # ---- cycle position -----------------------------------------
        gaps = [
            (current - mean) * 100
            for current, mean in ((margin, margin_mean), (roic, roic_mean))
            if current is not None and mean is not None
        ]
        trend_gap = statistics.fmean(gaps) if gaps else None
        if trend_gap is None:
            cycle_position = "unknown"
        elif trend_gap >= PEAK_TREND_GAP_PP:
            cycle_position = "peak"
        elif trend_gap <= TROUGH_TREND_GAP_PP:
            cycle_position = "trough"
        else:
            cycle_position = "mid"

        # ---- rules ---------------------------------------------------
        resilience_pass = (
            net_debt_ebitda is not None
            and coverage is not None
            and fcf is not None
            and net_debt_ebitda <= MAX_NET_DEBT_TO_EBITDA
            and coverage >= MIN_INTEREST_COVERAGE
            and fcf > 0
        )
        leverage_danger = (
            net_debt_ebitda is not None and net_debt_ebitda > DANGER_NET_DEBT_TO_EBITDA
        )
        margin_of_safety_pass = (
            fcf_yield is not None
            and is_meaningful_fcf_yield(fcf_yield)
            and fcf_yield >= MIN_FCF_YIELD
        ) or (
            ev_ebit is not None
            and is_meaningful_ev_ebit(ev_ebit)
            and ev_ebit <= MAX_EV_EBIT
        )
        quality_pass = (
            avg_roic is not None
            and avg_roic >= MIN_AVG_ROIC
            and positive_roic_years >= MIN_POSITIVE_ROIC_YEARS
        )
        cycle_pass = cycle_position != "peak"

        passed = {
            RULE_1_CYCLE.id: cycle_pass,
            RULE_2_RESILIENCE.id: resilience_pass,
            RULE_3_MARGIN_OF_SAFETY.id: margin_of_safety_pass,
            RULE_4_QUALITY.id: quality_pass,
        }

        deep = run_deep_checks(rows, price, market_cap, dcf)
        weighted = [
            WeightedResult(
                rule_id=rule_id,
                name=_RULE_NAMES.get(rule_id, rule_id),
                category="legacy",
                weight=_LEGACY_WEIGHTS[rule_id],
                passed=ok,
                detail="PASS" if ok else "FAIL",
            )
            for rule_id, ok in passed.items()
        ]
        weighted.extend(deep)
        verdict, score, confidence = weighted_verdict(weighted)
        # Marks' survival-first gate is not a score modifier: a balance sheet
        # above 4x net debt/EBITDA is an AVOID even when the weighted ratio is
        # comfortable. The score stays the weighted ratio (the red flag
        # explains the override).
        if leverage_danger:
            verdict = Verdict.AVOID

        metrics = {
            "cycle_position": cycle_position,
            "margin_trend_pp": round((margin - margin_mean) * 100, 2)
            if margin is not None and margin_mean is not None
            else None,
            "roic_trend_pp": round((roic - roic_mean) * 100, 2)
            if roic is not None and roic_mean is not None
            else None,
            "operating_margin": round(margin, 4) if margin is not None else None,
            "roic": round(roic, 4) if roic is not None else None,
            "avg_roic_5y": round(avg_roic, 4) if avg_roic is not None else None,
            "net_debt_to_ebitda": round(net_debt_ebitda, 2)
            if net_debt_ebitda is not None
            else None,
            "interest_coverage": round(coverage, 2) if coverage is not None else None,
            "fcf_yield": round(fcf_yield, 4) if fcf_yield is not None else None,
            "ev_ebit": round(ev_ebit, 2) if ev_ebit is not None else None,
            "history_years": len(rows),
            "current_price": price,
        }
        metrics.update(
            {check.rule_id.replace("marks.", ""): check.value for check in deep}
        )
        rule_outcomes = {
            RULE_1_CYCLE.id: "PASS" if cycle_pass else "FAIL",
            RULE_2_RESILIENCE.id: "PASS" if resilience_pass else "FAIL",
            RULE_3_MARGIN_OF_SAFETY.id: "PASS" if margin_of_safety_pass else "FAIL",
            RULE_4_QUALITY.id: "PASS" if quality_pass else "FAIL",
        }
        rule_outcomes.update(
            {
                check.rule_id: (
                    "PASS"
                    if check.passed is True
                    else "FAIL"
                    if check.passed is False
                    else "N/A"
                )
                for check in deep
            }
        )
        metrics["rule_outcomes"] = rule_outcomes
        if dcf is not None:
            metrics["dcf_intrinsic_value"] = getattr(
                dcf, "intrinsic_value_per_share", None
            )
            metrics["dcf_margin_of_safety"] = getattr(dcf, "margin_of_safety", None)

        reasons = self._reasons(metrics, passed, leverage_danger, market_cap, deep)
        red_flags = []
        if leverage_danger:
            red_flags.append(
                f"net debt/EBITDA {net_debt_ebitda:.1f}x > "
                f"{DANGER_NET_DEBT_TO_EBITDA:.0f}x: the balance sheet is the risk"
            )
        if cycle_position == "peak":
            red_flags.append(
                "returns above their own trend: mean reversion risk (Marks: "
                "the riskiest thing is the belief that there is no risk)"
            )
        red_flags.extend(
            f"{check.name}: {check.detail}" for check in deep if check.passed is False
        )
        reasons.append(f"verdict: {verdict.value}")

        return MethodologyResult(
            methodology=self.name,
            version=self.version,
            family=self.family,
            verdict=verdict,
            score=score,
            metrics=metrics,
            reasons=reasons,
            red_flags=red_flags,
            confidence=confidence,
            sources=[rule.source for rule in ALL_RULES]
            + [check.source for check in DEEP_CHECKS],
            passed_rules=[rid for rid, ok in passed.items() if ok]
            + [check.rule_id for check in deep if check.passed is True],
            failed_rules=[rid for rid, ok in passed.items() if not ok]
            + [check.rule_id for check in deep if check.passed is False],
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _current_price(ticker: str, prices: Any) -> float | None:
        getter = getattr(prices, "get_current_price", None)
        if not callable(getter):
            return None
        try:
            value = getter(ticker)
        except Exception:  # noqa: BLE001 — no price is not an error
            return None
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _dcf(ticker: str, rows: list[Any], prices: Any, price: float | None):
        """Best-effort DCF; missing beta/inputs degrade the rule to N/A."""
        if price is None or not rows:
            return None
        try:
            from backend.valuation.dcf import DCFValuation

            result = DCFValuation().evaluate(ticker, rows, prices)
        except Exception:  # noqa: BLE001 — DCF is an optional rule input
            return None
        if getattr(result, "margin_of_safety", None) is None:
            return None
        return result

    # ------------------------------------------------------------------
    @staticmethod
    def _reasons(
        metrics: dict,
        passed: dict,
        leverage_danger: bool,
        market_cap: float | None,
        deep=None,
    ) -> list[str]:
        reasons = [
            (
                f"Cycle: {metrics['cycle_position']} "
                f"(margin trend {metrics['margin_trend_pp']} pp, ROIC trend "
                f"{metrics['roic_trend_pp']} pp vs own history)."
            ),
            (
                f"Resilience: net debt/EBITDA {metrics['net_debt_to_ebitda']}x, "
                f"coverage {metrics['interest_coverage']}x, FCF yield "
                f"{metrics['fcf_yield']} -> "
                f"{'PASS' if passed[RULE_2_RESILIENCE.id] else 'FAIL'}."
            ),
            (
                f"Margin of safety: EV/EBIT {metrics['ev_ebit']} -> "
                f"{'PASS' if passed[RULE_3_MARGIN_OF_SAFETY.id] else 'FAIL'}."
            ),
            (
                f"Quality: 5y average ROIC {metrics['avg_roic_5y']} -> "
                f"{'PASS' if passed[RULE_4_QUALITY.id] else 'FAIL'}."
            ),
        ]
        if market_cap is None:
            reasons.append(
                "No market cap (price unavailable): the margin-of-safety rule "
                "could not use FCF yield / EV-EBIT."
            )
        for check in deep or ():
            mark = (
                "PASS"
                if check.passed is True
                else "FAIL"
                if check.passed is False
                else "N/A"
            )
            reasons.append(f"[{mark}] {check.name}: {check.detail}")
        return reasons

    def rules(self) -> list:
        return list(ALL_RULES) + [check.rule() for check in DEEP_CHECKS]

    def metadata(self) -> dict:
        return {
            "name": self.name,
            "label": self.name,
            "version": self.version,
            "family": self.family,
            "source": (
                "The Most Important Thing (2011) — public-knowledge "
                "reconstruction (book not available)"
            ),
            "known_limitations": [
                (
                    "qualitative subset: market-wide cycle temperature, the "
                    "pendulum of psychology, second-level thinking and the "
                    "credit cycle are not measurable from filings"
                ),
                (
                    "needs at least 3 fiscal years of history for a cycle "
                    "reading; the weighted confidence comes from rule coverage, "
                    "not from the length of the history"
                ),
                (
                    "financials abstain (leverage, coverage and EV/EBIT are "
                    "not comparable for banks and insurers)"
                ),
                (
                    "public-knowledge caveat: the Marks book was not available "
                    "on this machine, so no rule claims a page or a verbatim "
                    "quote; thresholds are published heuristics"
                ),
                (
                    "the own-history P/E rules use a constant-price proxy: FDB "
                    "has no period-end dates and the batch pipeline fetches no "
                    "point-in-time price history"
                ),
                (
                    "market-wide cycle temperature, the credit cycle and "
                    "second-level thinking are deferred: they need data this "
                    "system does not collect"
                ),
            ],
        }

    # ------------------------------------------------------------------
    def _insufficient(
        self,
        ticker: str,
        reason: str,
        verdict: Verdict = Verdict.INSUFFICIENT_DATA,
        na_reason: str | None = None,
    ) -> MethodologyResult:
        reasons = [reason]
        if verdict is Verdict.NOT_APPLICABLE:
            reasons.insert(
                0, na_reason if na_reason is not None else FINANCIAL_NA_REASON
            )
        reasons.append(f"verdict: {verdict.value}")
        return MethodologyResult(
            methodology=self.name,
            version=self.version,
            family=self.family,
            verdict=verdict,
            score=None,
            metrics={"financial_company": "financial" in reason},
            reasons=reasons,
            red_flags=[],
            confidence=Confidence.HIGH,
            sources=[rule.source for rule in ALL_RULES],
            passed_rules=[],
            failed_rules=[],
        )
