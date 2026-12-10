# VI as a personal tool (decision record)

## Context

Deep backtest 2009-2024 (16 fiscal years, point-in-time fundamentals, frozen
price snapshot) comparing 7 book methodologies against 6 index benchmarks,
2 active funds and 3 random baselines. Full detail in
`docs/backtest_analysis_2026-12-10.md` (§10).

The sample starts in 2009 because XBRL does not exist before June 2009. It
does **not** include 2008: the stress regimes here are the euro crisis
(2010-2011), China (2015-16), Q4 2018 and COVID 2020. They are corrections,
not systemic crashes. Delisted companies are in the signals but not in the
returns (no prices), so every CAGR is optimistic.

## What the data says

1. **No methodology beats random-20 with statistical significance over 16
   years.** 0/7 with p<0.05; 4/7 are significantly worse. Random-20 returned
   13.3% ± 1.5%.
2. **Fisher's edge does not survive the extension.** It returned 20.2% in
   2015-2024 but 14.0% in 2009-2024, below SPY (14.2%). Its 10-year edge was
   period-specific, not a property of the method.
3. **Graham does not protect in corrections.** 0/4 crisis windows, 0.9% CAGR
   over 16 years, upside capture 0.07 and no downside: it sat in cash and
   missed the recoveries. The hypothesis "Graham is defensive" is refuted by
   these data.
4. **Four of seven methodologies are significantly *worse* than random.**
   Graham (t=-8.2), Graham-Dodd (t=-8.8), Buffett-Clark (t=-3.4) and Marks
   (t=-2.9) all have p<0.05 in the negative direction. Only Buffett classic
   (13.2%, t=-0.0), Lynch (12.0%) and Fisher (14.0%, t=0.5) are
   indistinguishable from random. Marks has the best risk profile (upside
   0.63, downside 0.51) but pays for it with a much lower return.
5. **None beats QQQ (18.8%) and none beats SPY (14.2%).** Fisher is 0.2 pp
   below SPY; the 10-year edge is gone.
6. **Survivorship bias inflates all of it.** Failed companies are absent from
   the returns, so the real numbers are worse.

## Decision

**VI is a personal tool, not a commercial product.**

Reasons:

1. **The edge is fragile**: 0/7 methodologies beat random with significance
   over 16 years. Selling "canonical methodologies with backtesting" would be
   selling something the backtest itself says does not work.
2. **The survivorship bias is structural**: without paid delisted prices, the
   product cannot make an honest return claim.
3. **The honest pitch would be negative**: "use this checklist, it does not
   beat the market" is not a product.
4. **The value is real but personal**: discipline, coverage and a repeatable
   process for my own decisions.

## What VI is useful for

1. **Quality checklist**: run Graham, Buffett, Lynch and Marks before buying;
   reduce 500 candidates to 30. The decision is still mine.
2. **Discipline**: it forces me to look at the numbers before buying.
3. **Historical analysis**: understand why a company passed or failed a
   filter at a point in time.
4. **Learning**: building it taught more than buying it ever would.

## What VI is not

1. **An alpha generator**: the backtest says no.
2. **A commercial product**: nobody pays for a tool that documents its own
   lack of edge.
3. **A substitute for judgment**: it is a filter, not a signal.

## Next steps

- **VI is frozen at v0.42.0.** No more methodology sprints.
- Personal use: analysis of my own investments.
- Technical portfolio: the repository and this record.
- **Next project: EmigraFácil** (market validation).
