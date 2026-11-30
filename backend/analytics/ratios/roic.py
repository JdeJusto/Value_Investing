from backend.analytics.calculator import MetricCalculator


class RoicCalculator(MetricCalculator):
    def calculate(
        self,
        ebit: float | None = None,
        tax_rate: float = 0.21,
        total_debt: float | None = None,
        equity: float | None = None,
        cash: float | None = None,
        **kwargs,
    ) -> float | None:
        if ebit is None or total_debt is None or equity is None or cash is None:
            return None
        if equity <= 0 or total_debt < 0:
            return None
        nopat = ebit * (1 - tax_rate)
        invested_capital = total_debt + equity - cash
        if invested_capital <= 0:
            return None
        return nopat / invested_capital


class IncrementalRoicCalculator(MetricCalculator):
    def calculate(
        self,
        ebit_current: float | None = None,
        ebit_prior: float | None = None,
        tax_rate: float = 0.21,
        debt_current: float | None = None,
        debt_prior: float | None = None,
        equity_current: float | None = None,
        equity_prior: float | None = None,
        cash_current: float | None = None,
        cash_prior: float | None = None,
        **kwargs,
    ) -> float | None:
        if (
            ebit_current is None
            or ebit_prior is None
            or debt_current is None
            or debt_prior is None
            or equity_current is None
            or equity_prior is None
            or cash_current is None
            or cash_prior is None
        ):
            return None
        if (
            debt_current < 0
            or debt_prior < 0
            or equity_current <= 0
            or equity_prior <= 0
        ):
            return None
        nopat0 = ebit_current * (1 - tax_rate)
        nopat1 = ebit_prior * (1 - tax_rate)
        ic0 = debt_current + equity_current - cash_current
        ic1 = debt_prior + equity_prior - cash_prior
        if ic0 <= 0 or ic1 <= 0:
            return None
        delta_nopat = nopat0 - nopat1
        delta_ic = ic0 - ic1
        if delta_ic <= 0:
            return None
        return delta_nopat / delta_ic
