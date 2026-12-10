## [Unreleased]

### Fixed (pending next release)

## [0.42.0] - 2026-12-10

### Added
- **Backtest extendido 2009-2024 (16 ejercicios)**: añade la eurocrisis
  (2010-2011), China (2015-16), el Q4 de 2018 y el COVID (2020) al análisis
  anterior de 2015-2024.
- **Análisis por régimen**: CAGR/Sharpe/MaxDD por sub-periodo, upside/downside
  capture, t-stat contra random-20 por régimen y contribución de cada régimen
  al CAGR total.
- **`docs/vi_as_personal_tool.md`**: decisión estratégica basada en los datos.
  VI queda como herramienta personal y se congela en v0.42.0.

### Findings (2009-2024, gross returns)
- **0/7 metodologías baten a random-20 con p<0.05** y **4/7 quedan
  significativamente por debajo** (Graham, Graham-Dodd, Buffett-Clark,
  Marks). Random-20: 13,3% ± 1,5%.
- **Fisher no sobrevive a la extensión**: 20,2% en 2015-24 → 14,0% en 2009-24,
  por debajo de SPY (14,2%). Su edge era específico del periodo.
- **Graham no protege en correcciones**: 0/4 ventanas, 0,9% de CAGR y captura
  de upside 0,07; se quedó en cash y se perdió los rebotes.
- Buffett classic (13,2%), Lynch (12,0%) y Marks (9,0%) no se distinguen del
  azar. Ninguna bate a QQQ (18,8%).

### Notes
- **2009-2024 no captura 2008**: XBRL empieza en junio de 2009. Los regímenes
  de estrés son correcciones, no crashes sistémicos.
- **Survivorship bias persiste**: delisted en señales, no en retornos.
- **VI congelado**: no más sprints de metodologías. Próximo foco: EmigraFácil.

## [0.41.0] - 2026-12-10

### Added
- **`scripts/deep_backtest.py`**: batch runner for 7 book methodologies,
  6 index benchmarks, 2 active funds and 3 random baselines (5, 20 and
  random-tiered), with CAGR, Sharpe, Sortino, max drawdown, alpha/beta vs SPY,
  bootstrap 95% CI and a t-stat against random-20.
- **Frozen price snapshot**: every price is written to
  `data/backtest_snapshots/` and can be replayed with `--price-snapshot`, so
  two runs produce the same result without touching the network.
- **`docs/backtest_analysis_2026-12-10.md`** and the JSON dataset behind it.

### Findings (2015-2024, gross returns)
- Only `fisher_quantitative_subset` (+20.3%) beats the random-20 baseline
  (+13.7%) with p<0.05; `buffett_classic` and `lynch_garp` are close to random.
- None of the methodologies beats QQQ (+20.8%); one beats SPY (+15.7%).
- `graham_dodd` stayed in cash for the whole period; `graham` returned 3.1%.

### Notes
- **Survivorship bias persists in returns**: delisted fundamentals are in the
  signals but delisted prices are not, so every CAGR is optimistic.
- `greenblatt` is excluded by the engine (point-in-time ranking, look-ahead);
  `SEQUX` has no Yahoo price history and is omitted.
- 10 years is a short sample; the bootstrap CI is the honest uncertainty
  measure, the t-stat only ranks strategies.

## [0.40.0] - 2026-12-09

### Fixed
- **Research-grade backtest with delisted samples**: a sample with no usable
  prices (removed constituents are not served by Yahoo) no longer fails with
  ``max() iterable argument is empty``. It returns an empty report with the
  survivorship note, so the historical universe can be evaluated for signals
  even when returns cannot be computed.

### Notes
- Requires Financial-DataBase 0.7.0+ for delisted constituents.
- Prices for delisted tickers are still missing; they are skipped in the
  return calculation, not silently replaced.

## [0.39.0] - 2026-12-09

### Added
- **`vi filing section <ticker> <section>`**: prints a section extracted by
  Financial-DataBase from the latest 10-K/20-F (`business`, `risk_factors`,
  `properties`, `legal_proceedings`, `mda`, `market_risk`,
  `financial_statements`, `controls`). Flags: `--year`, `--json`.
- **Streamlit Filings tab**: an "Extracted sections (FDB 0.6.0)" expander lists
  the available sections with character count and sha256, and shows the full
  text.

### Fixed
- **CLI exit codes**: `main()` now propagates an integer returned by a command,
  so `filing open/url` failures exit non-zero instead of 0.

### Notes
- Requires FDB 0.6.0+ for the extracted sections; older FDB versions degrade to
  an empty list (the command explains how to run the extraction).

## [0.38.1] - 2026-12-08

### Fixed
- **Typed expense core read**: the optional `core_financials` read narrows
  to `dict` and the company name to `str`, so pyright stays at 56 errors
  (baseline updated from 57).

## [0.38.0] - 2026-12-08

### Fixed
- **Latest FY reader ignores non-statement namespaces**: `expense_service.py`
  and `facts_mixin.py` now restrict the latest fiscal year to
  `namespace IN ('us-gaap', 'ifrs-full')`. Fee data (`ffd`) and other filing
  namespaces were pushing the "latest year" past the newest real statements
  (589 of 6,897 companies had a newer non-statement FY).

### Changed
- **Expense service reads FDB `core_financials` first**: `advertising_expense`,
  `research_development`, `sga` and `depreciation_amortization` now come from
  FDB's normalized columns (source of truth), with the raw XBRL tag mapping
  kept as fallback for anything FDB does not cover yet.
- **Requires FDB 0.5.0+** for the new columns; older FDB versions keep working
  through the tag fallback (the optional read degrades to `{}`).

### Notes
- Field-level coverage in the 15-company sample rose from 26.9 to 43.5
  resolved fields per company (+61%) after FDB 0.5.0.

## [0.37.6] - 2026-12-08

### Changed
- **Type debt**: replaced dynamic `type("_R", (), {})()` cache records with
  `SimpleNamespace`, typed the heterogeneous price cache as `Any`, and added
  None guards in the Lynch/Marks revenue CAGR. Pyright errors drop from 88 to
  57 (baseline updated).

## [0.37.5] - 2026-12-08

### Changed
- **Type debt**: cast `RealDictRow` query results to `dict` in the FDB gateway
  and narrow an optional float in the UI adapter, cutting pyright errors from
  108 to 88 (baseline updated).

### Verified
- **UI coverage**: `ui/` is now part of the coverage source; the full suite
  runs 3,112 tests with 76.63% total coverage (above the 70% threshold).

## [0.37.4] - 2026-12-07

### Changed
- **Dependencies**: dropped unused `gitpython`/`asyncpg` and the legacy
  `black`/`isort`/`flake8` dev-dependencies (ruff is the single formatter and
  linter). `DATABASE_URL` default now points at `psycopg2` (the only driver the
  app uses) instead of the unused `asyncpg`.
- **Type debt**: narrowed None/operator errors in the methodology rules,
  cutting pyright errors from 121 to 108 (baseline updated).

### Fixed
- **Lock pins**: re-pinned `pyarrow` to 25.0.1 and `websockets` to 16.1.1 after
  a lock regeneration reintroduced the deferred majors.


### Fixed
- **Real-database verification**: all 6 `tests/integration` tests pass against a
  live Financial-DataBase (8,023 companies), confirming PIT reads serve the
  original 10-K value (not a later restatement), S&P 500 membership follows
  additions/removals, and balance-sheet share counts flow through to Graham
  valuation. FX conversion now applies to every monetary field (not just the 8
  core fields) and incomplete debt totals are marked unknown instead of
  fabricating a total.


### Fixed
- **Daily workflow baseline protection**: `daily_state.json` is no longer
  overwritten by a degraded run (skipped network stage or JSON fallback) or
  by a limited run (`--limit`). Limited-but-healthy runs merge their scores
  into the existing baseline instead of replacing it, so `SELL_WARNING`
  comparison against the previous day is not destroyed by a partial run.
- **Consensus protection**: the consensus artifact is no longer written by a
  degraded run.
- **Exit code hygiene**: `_exit_code` now returns `EXIT_PARTIAL` (1) when the
  JSON fallback served incomplete fundamentals, not just when a network stage
  was skipped.
- **systemd unit**: `deploy/systemd/value-investing-daily.service` now waits
  for PostgreSQL, SEC EDGAR and Yahoo Finance before starting (`ExecStartPre`),
  sets `VI_REQUIRE_FDB=1` so a missing DB fails loud instead of silently
  falling back to the legacy JSON store, and fails after 5 minutes instead of
  running against a half-initialized host.


### Added
- **CI integration-tests job**: PostgreSQL service container, FDB schema
  migrations, minimal seed data, and `tests/integration` run with
  `FINANCIAL_DATABASE_URL`. Registers the `integration` pytest mark.
- **CI lint**: `ruff check . && ruff format --check .` on every push/PR.
- **CI pyright baseline**: `pyright-baseline.json` locks the current type
  debt; CI fails only on *new* type errors (see `pyright-baseline.json`).


### Fixed
- **Strategy backtest integrity**: require real annual prices, pair each FY
  analysis with the following year's return, and preserve/report portfolio
  weights when selected tickers lack a price observation.
- **Sparse-history growth metrics**: revenue CAGR uses the fiscal-year span;
  FCF/debt trends require disjoint windows; YoY deltas skip fiscal-year gaps;
  missing FCF growth no longer scores as zero.
- **Split-adjusted per-share methodology inputs**: Graham, Lynch, Graham-Dodd
  and Fisher now use one normalized post-split share count; Graham's earnings
  growth and P/E use per-year EPS rather than aggregate net income divided by
  today's raw share count.
- **Capital ratios with distress/missing inputs**: ROE, P/B, D/E, ROIC and
  CROIC now abstain on non-positive equity/capital or unreported debt instead
  of presenting sign-inverted or fabricated values; negative equity also
  triggers the screener debt-health cap.
- **FDB balance-sheet completeness**: preserve reported inventory and
  non-current debt in normalized rows; do not publish `total_debt` when only
  one portion is reported, unless the filing provides an aggregate that
  explicitly includes current maturities.

## [0.36.0] - 2026-11-24

### Removed
- **Android app** (`mobile/`): Expo/React Native sources, Jest config, EAS
  build, npm overrides and the `Mobile Release` workflow that built and
  uploaded the APK on every `v*` tag. Published APKs remain available as
  assets of their existing releases.
- **REST API** (`backend/api/`, `tests/api/`): FastAPI app, routes, auth,
  response envelopes and the 125 API tests. The CLI and Streamlit never
  depended on it.
- **Web frontend** (`frontend/`): React/Vite app, its build, npm Dependabot
  entry and the `Frontend` CI job; it consumed the API and had no standalone
  use.
- **Container stack**: `Dockerfile.backend`, `Dockerfile.frontend`,
  `docker-compose.yml` and `nginx.conf`, all of which only served the API and
  frontend.
- **API-only Python modules**: `backend/core/security.py`,
  `backend/core/database.py`, `backend/models/`, `backend/schemas/`,
  `backend/tasks/`, plus the legacy npm audit gate and its allowlist.
- **API/mobile docs and probes**: `docs/api_*.md`, `docs/mobile_*.md`,
  `docs/security_review_2026-11-11.md` and `scripts/dev_emulator.sh`.

### Changed
- **Dependencies**: dropped `fastapi`, `celery`, `passlib`, `pyjwt`,
  `pydantic-settings`, `redis` and `bcrypt` from the Pipfile and the
  Streamlit requirements. `pydantic` and `uvicorn` remain only as transitive
  dependencies of `edgartools` and `streamlit`.
- **Structured logging**: `configure_logging` now lives in
  `backend/logging_config/` and is shared by the CLI, workflow and Streamlit
  instead of living under the API package.
- **CI and Dependabot**: only the Python unit/compile jobs and
  `github-actions` updates remain.
- **Alembic**: `env.py` registers the adapter models; the historical
  migrations are kept so existing databases keep a valid revision chain.

## [0.35.0] - 2026-11-21

### Added
- **`vi expenses <ticker>`**: XBRL-disclosed expense lines (marketing /
  advertising, R&D, SG&A, G&A, occupancy, utilities/electricity and D&A).
  `--year` selects the fiscal year; `--json` returns the source tag and the
  reason for every undisclosed line.
- **Expense-line model** (`backend/repositories/expense_lines.py`): generic
  tag map + per-ticker overrides (`expense_overrides.py`). A missing tag is
  `is_disclosed=False`, never 0; banks/REITs are explicitly `not applicable`.
- **Streamlit**: new **Expenses** tab in Analysis with the same lines and
  source/status column.
- **Pilot**: 23 S&P 500 tickers across staples, retail, tech, industrials,
  utilities, banks, pharma and energy. 19/23 disclose at least one mapped
  line (60/161 potential lines, 37%); no overrides were needed.
- **Coverage documentation** (`docs/expense_lines.md`): S&P 500 coverage per
  line, pilot matrix, gaps and override policy.

### Notes
- S&P 500 coverage: marketing 45%, R&D 46%, SG&A 59%, G&A 29%, D&A 73%,
  COGS 71%; `OccupancyExpense` and `UtilitiesExpense` are **0%** in the
  index (electricity is inside occupancy/COGS or a note, not a standalone
  tag).
- Non-USD filers are converted to USD at the fiscal-year FX rate implied by
  core revenue.
- The 10-K text parser for companies without XBRL tags (and for
  electricity/occupancy) is deliberately out of scope; no values are
  estimated or scraped here.
- Banks/REITs show every line as `not applicable` with the reason.
- 3,083 unit tests + 125 API, ruff 0/0.

## [0.34.10] - 2026-11-18

### Fixed
- **`Shares outstanding` display for ADRs**: `analyze-full` now labels the
  ADS count (`2,404,375,000 ADS (1 ADS = 8 ord.)`) instead of the raw
  ordinary-share count (`19,235,000,000`). Consistent with Market Cap and
  P/E, which already used ADS.
- **`Debt/Equity` N/A in `analyze-full`**: the v0.34.9 value (0.05) existed
  but stale analysis-cache entries (`ANALYSIS_VERSION=3`) kept serving the
  old row. The cache version is now **4**, so pre-v0.34.9 fundamentals are
  recomputed. `BABA` shows D/E 0.05 with the default cache.
- **Streamlit PER 2 → 14**: the scorecard's `pe_absolute` rule (used by the
  P/E-vs-peer chart) divided a USD market cap by the filing-currency
  `net_income` (CNY). It now prefers the normalized row (`net_income` in
  USD, ADS-adjusted shares), matching the CLI: **14.04x** for BABA, not
  2.03x. FCF yield in the same scorecard path uses the normalized FCF.

### Notes
- Remaining BABA N/A (FCF, Owner Earnings, CROIC, DCF, Margin of Safety and
  historical FCF yield) are **legitimate**: the FY2024–FY2026 20-F filings
  do not tag capex. Documented in `docs/data_gaps_investigation.md`; no
  estimate is substituted.
- After deploying, clear Streamlit's data cache (`st.cache_data.clear()` /
  restart) once so the browser does not keep the old P/E chart.
- 3,072 unit tests + 125 API, ruff 0/0.

## [0.34.9] - 2026-11-18

### Fixed
- **ADR shares outstanding**: 20-F facts store ordinary shares, but the
  quoted price is per ADS. The repository now divides by
  `EntityListingDepositoryReceiptRatio` when filed (BABA 8:1) and by the
  verified `backend/repositories/ads_ratios.py` table otherwise (PDD 4,
  JD 2, TSM 5, TM 10, SNY/AZN 0.5, ...). BABA shares: 19.47B ordinary →
  **2.404B ADS**; the analysis table now shows them.
- **ADR EPS / historical P/E**: `net_income_usd / ADS shares` replaces the
  ordinary-share EPS, and prices are per ADS. BABA FY2024 P/E moved from
  **123** to **15.4** (FY2026: 18.8); market cap is now price × ADS.
- **IFRS cash flow / capex**: mapped
  `CashFlowsFromUsedInOperatingActivities`,
  `PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities` and
  the combined intangibles variant (AZN, BTI, SAP, SNY, TM, TSM). FCF is
  now available for AZN ($11.8B) and TSM ($26.6B).
- **USD conversion for non-core fields**: OCF, capex, FCF, total debt and
  gross profit are converted with the period FX implied by
  `revenue_usd / revenue`, so FCF yield, D/E and DCF compare USD with USD
  for BABA (CNY), BTI (GBP), SAP/SNY (EUR), TM (JPY) and TSM (TWD).
- **Debt / Equity**: `ConvertibleDebtNoncurrent` counts as long-term debt
  (BABA FY2026 D/E 0.05 instead of N/A).
- **Sector / Industry in `analyze-full`**: reads FDB
  `companies.sector`/`industry` first (BABA → Consumer Cyclical / Internet
  Retail) instead of the US-only legacy repository.
- **Shares column**: the analysis result now exposes `shares_outstanding`,
  so `analyze-full` no longer prints N/A when the balance sheet has it.
- **CI npm audit gate**: a new `picomatch` high advisory
  (`GHSA-fc5q-39xc-vjpf`, range `*`, no patched version) cascaded through
  Expo CLI/Metro (mobile) and Vite/fdir/tinyglobby (frontend), failing the
  strict `npm audit --audit-level=high` steps even though v0.34.8's Python
  dependency fix was correct. `scripts/npm_audit_gate.py` now fails on any
  high/critical finding except GHSAs explicitly listed in
  `config/npm_audit_allowlist.txt`; critical findings are never allowed.
  The allowlist contains only the unfixable picomatch advisory.
- `docs/security.md` records the accepted risk and the new gate.

### Notes
- v0.34.8's security bumps are included and Dependabot #85 (dnspython
  2.9.2) and #84 (opentelemetry-api 1.45.2) are closed.
- Pins preserved: pyarrow 25.0.1, soupsieve 4.0.0, websockets 16.1.1,
  fastapi 0.150.0.
- BABA still has FCF/DCF/Owner Earnings/CROIC/Margin of Safety N/A: its
  FY2024–FY2026 20-F filings do not tag any capex concept (only
  intangibles). The DCF reports `no free cash flow: operating cash
  flow/capex missing`; no estimate is fabricated. PDD and TM have the same
  data gap.
- AZN and BIDU still show shares N/A: their SEC filings carry no
  `EntityCommonStockSharesOutstanding`/weighted-average share fact.
- No methodology thresholds, scoring logic, price providers or backtest
  changes.
- 3,069 unit tests + 125 API, ruff 0/0.

## [0.34.8] - 2026-11-18

### Security
- **dnspython 2.9.2** (Dependabot #85, high): fixes excessive memory and CPU
  use when parsing malicious WKS records (`GHSA-vvf4-9x63-8xvv`,
  `CVE-2026-128089`).
- **opentelemetry-api 1.45.2** (Dependabot #84, moderate): fixes a
  quadratic-time traceparent parsing denial of service
  (`CVE-2026-126360`, `GHSA-mf5v-w3w3-f6cg`).

### Notes
- Both are transitive dependencies; updated directly in `Pipfile.lock`
  without re-resolving the full lock.
- Pins preserved: pyarrow 25.0.1, soupsieve 4.0.0, websockets 16.1.1,
  fastapi 0.150.0. `test_pipfile_lock_pins.py` is green.
- `pipenv verify` and `pipenv install --deploy --dev` pass with the new lock.
- 3,054 unit tests + 125 API, ruff 0/0.

## [0.34.7] - 2026-11-17

### Verified
- **Daily workflow end-to-end after the v0.34.6 race fix**: a full
  `python -m scripts.daily_workflow` run (500 tickers) completed in
  **53m28s** with the run state archived at stage `done`, the daily report
  written and no `FileNotFoundError`/`PermissionError` or
  `workflow failed at stage` entry. 499/500 companies produced a row;
  `HONA` reported `analysis: no data` (expected data gap).
- A controlled 8-ticker run (`--out /tmp/... --no-update --no-prices
  --workers 4`) exited **0** in 31s and exercised the concurrent screener
  state writes.
- Portfolio polish re-verified live: HSY → Consumer Staples, PDD →
  Consumer Discretionary, CMCSA → Communication Services, LULU →
  Consumer Discretionary; sector exposure has no `N/A`; PDD keeps
  `Buffett score 47` with `Signal (screener) HOLD` (documented).

### Changed
- `vi portfolio view` thesis preview is capped at **40 characters** (was 48),
  with `...` for longer texts; `vi portfolio thesis <ticker>` still prints
  the full text.

### Notes
- Sector enrichment, clarified columns (`Buffett score`,
  `Signal (screener)`) and the thesis CLI/menu option were shipped in
  **v0.34.3**; this release confirms them and does not duplicate the logic.
- No new concurrency bug appeared; the mkstemp save from v0.34.6 held
  through the real full run.
- 3,054 unit tests + 125 API, ruff 0/0, theme 26/4 unchanged.

## [0.34.6] - 2026-11-17

### Fixed
- **Race condition in `run_state._save_locked`**: concurrent saves (screener
  workers, or two workflow processes) all wrote to
  `daily_run_state.json.tmp`. The first `os.replace` consumed it and the
  next writer raised `FileNotFoundError` at the rename. Each save now uses a
  unique `tempfile.mkstemp` name in the target directory, fsyncs, renames
  atomically and removes the temp file on failure. The per-instance lock is
  kept, but correctness no longer depends on it.
- **Misleading workflow error**: the top-level handler said "workflow failed
  to start" for exceptions raised minutes into the run. It now reports the
  actual stage (`load_universe`, `sec_refresh`, `prices`, `analysis`,
  `screener`, `alerts`, `consensus`, `report`) in both the log and stdout.

### Documentation
- `docs/runbook_daily.md`: SEC preflight 403 requires a compliant
  `SEC_USER_AGENT` with a contact email; the workflow skips the SEC refresh
  and continues with stored fundamentals.

### Notes
- SEC 403 is not a crash. `SEC_USER_AGENT` is set in `.env` and verified with
  `data.sec.gov` (HTTP 200).
- Regression test: 8 threads × 20 saves across **two** RunState instances
  (independent locks) complete without errors and leave valid JSON and no
  temp files.
- 3,054 unit tests + 125 API, ruff 0/0.

## [0.34.5] - 2026-11-14

### Fixed
- **`vi consensus <ticker>` no longer requires a precomputed file.** The
  command runs the eight methodologies directly on the ticker (fundamentals
  + optional price/market cap/beta) and prints the same table. `--universe`
  is accepted for compatibility but ignored; this fixes
  `vi consensus AAPL --universe nasdaq100` asking to run a script.
- **Menu: `[3] Consensus` no longer asks for a universe.** It only asks for
  the ticker; the universe is irrelevant for a single company.
- **Per-universe consensus cache.** The batch script names its output
  `consensus_<date>.json`, so computing two universes on the same day could
  overwrite one. Auto-compute now writes to a scratch directory and moves
  the result to `data/consensus/consensus_<date>_<universe>.json`;
  `load_report` still selects by the payload universe.

### Added
- **`vi consensus-ranking --universe X` auto-computes** when the precomputed
  file is missing: prints `Computing consensus for 'X' (~2-5 min)...`, runs
  `scripts.compute_consensus_rankings.main()` in-process, caches the result
  and renders the ranking. The second run is instant.
- **`--no-compute`** for `consensus-ranking`: fail fast and list the
  universes that already have a file (for scripts/CI).
- **Menu availability markers** for `[4] Consensus ranking`: `✓ ready` when
  a file exists, `⚙ computes ~3min` otherwise.
- `available_consensus_universes()` reads the payload `universe` (files are
  date-named, not universe-named).

### Notes
- `scripts/compute_consensus_rankings.py` is unchanged and remains the batch
  tool; auto-compute calls its `main()`.
- Missing-file messages now list the available universes and point to
  `vi consensus-ranking --universe X` instead of a developer command.
- Measured: nasdaq100 auto-compute 23 s; Russell 2000 414 s (1,204 KB file);
  second run 1 s. `vi consensus AAPL` works with no file at all.
- 3,052 unit tests + 125 API, ruff 0/0.

## [0.34.4] - 2026-11-13

### Added
- **`vi filing open <accession>`** and **`vi filing open <ticker> <N>`**:
  open a filing's SEC EDGAR index in the system browser. With no graphical
  session (SSH or headless) the URL is printed instead.
- **`vi filing url <accession> | <ticker> <N>`**: print only the URL.
- **`vi filings <TICKER> --open [N]`**: open the newest match (`--open`) or
  the Nth row (`--open 3`) without a separate command.
- **Interactive menu**: after listing filings, prompts
  `Open a filing in browser? [1-N]` and opens the selected filing.

### Changed
- **Filings table**: the `Link` column (which rendered an OSC 8 `open` that
  did nothing in many terminals) is replaced by a `#` index column.
  `--urls` now adds a raw `URL` column. A caption shows
  `vi filing open <TICKER> <N>` and `--open <N>`.
- `vi filings --open` keeps its old meaning (newest match) and now also
  accepts a 1-indexed row number.

### Notes
- `webbrowser` is stdlib; no new dependency.
- SSH/headless detection uses `SSH_CLIENT`, `SSH_TTY`, `DISPLAY` and
  `WAYLAND_DISPLAY`; macOS is treated as having a browser.
- URLs use the SEC EDGAR index (`<accession>-index.htm`), built from CIK +
  accession. The UI's existing clickable links are unchanged.

### Measured
- `vi filing url LULU 1` and `vi filings LULU --limit 3 --open 2` return the
  expected `https://www.sec.gov/Archives/edgar/data/1397187/...-index.htm`.
- 3,048 unit tests + 125 API, ruff 0/0.

## [0.34.3] - 2026-11-13

### Fixed
- **Portfolio sector exposure**: `vi portfolio view` and `vi portfolio
  performance` now read `companies.sector` from FDB and map the Yahoo labels
  to GICS (`Consumer Defensive` → `Consumer Staples`, `Consumer Cyclical` →
  `Consumer Discretionary`, `Technology` → `Information Technology`). Sector
  exposure no longer shows `N/A: 100%`; missing metadata is `Unknown`.
- **Portfolio signal clarity**: the columns are now `Buffett score` and
  `Signal (screener)`. `Signal` comes from
  `backend/screener/signals.py::generate_signal` (rank + composite +
  confidence + a `Buffett < 40` floor), **not** from the Buffett verdict.
  PDD with Buffett 47 + HOLD is therefore expected: 47 clears the screener
  floor but not the methodology's 50-point AVOID band.

### Added
- **`vi portfolio thesis <ticker> --set/--show/--clear`** and
  **`--set-from-file FILE`**: attach an investment thesis to a position.
  The interactive menu adds **[6] Thesis** (select position → set/clear →
  text), renumbering Refresh through Backtest by one.
- `Sector` column in `vi portfolio view`; `vi portfolio performance` groups
  by the canonical sector.

### Notes
- `data/portfolio.json`: `thesis` is optional and nullable. Existing
  portfolios load unchanged; no migration is needed.
- `vi portfolio view` prints a 48-character thesis preview; `--show` prints
  the full text.
- `vi rank --universe sp500` takes ~2 min by design (fundamentals-bound, not
  prices); use `--universe demo` for quick checks.
- `docs/portfolio_methodology.md` documents each column and the
  score-vs-signal distinction.

### Measured
- HSY → Consumer Staples, PDD → Consumer Discretionary, CMCSA →
  Communication Services; sector exposure 56% / 33% / 11%, no `N/A`.
- 3,033 unit tests + 125 API, ruff 0/0, theme 26/4 unchanged.

## [0.34.2] - 2026-11-13

### Fixed
- **Batch operations no longer cascade through FMP/Tiingo.** `vi rank
  --universe sp500` (and the screener/consensus prefetch) used one price
  request per ticker; with free tiers (FMP 250/day, Tiingo 50/hour) that
  could never finish and produced hundreds of 429/403 lines. Batch paths now
  use Yahoo's bulk downloader (`yf.download`, one request per 100-ticker
  chunk) and only fall back per ticker for names the batch answered without
  a price.
- **FMP quote uses the stable API.** `stable/quote` replaces the deprecated
  `api/v3/quote` (403 on free accounts); `historical-price-eod/dividend-
  adjusted` was already stable.
- **Circuit breaker.** After 3 consecutive 429/403 responses a provider is
  disabled for 60 s and skipped by the fallback chain. It logs one warning
  per outage instead of one per ticker; 500/timeouts do not trip it.
- **Graceful batch degradation.** If Yahoo's bulk request fails (429/401),
  the rank does not launch 500 per-ticker `.info` calls for market caps and
  betas: they degrade to `None` and the run still completes.

### Added
- `PriceService.get_batch_prices()`: cached bulk current prices for many
  tickers (Yahoo batch, chunks of 100).
- `CircuitBreaker` in `backend/services/price_providers` with injectable
  clock, rate-limit-only counting and a single log line per outage.
- Tests for bulk parsing, cache reuse, batch failure without cascade, partial
  fallback, the circuit breaker and the FMP stable quote.

### Documentation
- `docs/price_providers.md`: rate-limit table, batch-vs-single rule and
  circuit-breaker behavior.

### Measured
- `vi rank --by buffett_clark --top 20 --universe sp500` under a Yahoo 429:
  **143 s and rc=0**, with **0 provider error lines** (only delisted-ticker
  warnings). Before the fix it did not finish (killed at 219 s with hundreds
  of fallback requests). The <30 s target needs a healthy Yahoo; that was not
  reproducible while testing because the IP was rate-limited.

### Notes
- `PRICE_PROVIDER` semantics are unchanged: single-ticker commands still use
  the configured order (Tiingo → FMP → Yahoo in the local `.env`).
- Free tiers are not batch-safe; a paid FMP/Tiingo plan is required for bulk
  use. Yahoo bulk remains the default for batches.

## [0.34.0] - 2026-11-13

### Added
- **Research-grade backtest** (`vi backtest --research-grade`, requires
  Financial-DataBase 0.4.0+): point-in-time fundamentals, historical S&P 500
  membership, transaction costs, rebalancing, per-name sizing cap and
  replayable price snapshots. `--legacy` keeps the pre-0.34.0 PoC behavior.
  - Fundamentals: `financial_facts.filing_date <= as_of` and
    `period_end <= as_of`; restatements filed later are invisible.
  - Universe: `sp500_constituents` half-open intervals at the entry date.
  - Costs: `--tc-bps` (default 10) and `--tc-fixed` (default 0).
  - Rebalancing: `--rebalance annual|quarterly|threshold` (default annual).
  - Sizing: `--sizing tier|equal` plus `--max-weight` (default 20%). With
    fewer than five names the unfilled remainder stays in cash.
  - Reproducibility: `--save-snapshot` / `--price-snapshot` store and replay
    every `(ticker, date, price)` used by the run.
- `PitMixin` in the FDB repository: `list_years_pit`,
  `get_core_financials_pit`, `get_sp500_universe`.
- FDB 0.4.0 requirement: `sp500_constituents` (1,262 intervals / 1,209
  tickers), `companies.delisted_at` and the PIT index.

### Changed
- `analyze-*` commands are marked `[deprecated]` in `--help`; use
  `vi scorecard <ticker>`.
- Backtest output reports PIT coverage, survivorship status, sizing,
  rebalancing, turnover and cost drag when `--research-grade` is active.
- `docs/backlog.md` consolidated; `LEARNINGS.md` moved to `docs/learnings.md`.

### Fixed
- Removed 401 legacy (pre-SHA-256) price-cache files from local caches; the
  hashed cache is the only format the service reads.
- Mobile: zod 4.6.7 and glob 14.0.6 patched via npm overrides; a `Mobile
  (audit, lint, test)` job now runs in CI.

### Documentation
- `docs/backtesting_design.md`: research-grade mode, PIT SQL, costs,
  rebalancing, snapshots and what remains unsolved (delisted prices,
  market impact, intra-year index events).
- `docs/sprint_v034_decisions.md`: Q1–Q8 answers and the FDB diagnostics.

### Measured
Research-grade, 2015–2024, `--limit 400` per year (historical membership),
10 bps costs, 20% cap, annual rebalancing:

| Methodology | PoC CAGR | Research CAGR | PoC Sharpe | Research Sharpe |
|---|---:|---:|---:|---:|
| `buffett_classic` | 22.14% | **17.08%** | 1.489 | **1.299** |
| `graham` | 9.85% | **4.41%** | 0.366 | **0.482** |

- PIT coverage: 3,332 / 4,000 member-years (83.3%); 529 distinct Buffett
  tickers evaluated.
- Buffett: opportunity set 14.04%, SPY 15.73%, 64 signals (57 STRONG + 7 BUY).
- Graham: 10 signals across 6 invested years; most of the book stays in cash.
- Transaction costs alone are ~0.08%/year, so the PoC→research delta comes
  mainly from the PIT lag (entry in February), the historical membership and
  the 20% cap, not from costs.

### Notes
- Survivorship bias is **not** corrected: Yahoo no longer serves delisted
  symbols, so removed constituents without a live price are skipped and the
  run says so (`config.survivorship_bias: true`).
- The fja05680 membership snapshot ends 2026-08-18; current-composition
  overlap with Wikipedia is 496/503. Backtests ending in 2024 are unaffected.
- The legacy PoC remains the default so previously published numbers stay
  comparable; cite only `--research-grade` results.

## [0.33.0] - 2026-11-12

### Changed
- **VI consumes FDB 0.3.0 `*_usd` columns**: the scorecard, ranking, DCF and
  backtest monetary fields now come from `revenue_usd`, `net_income_usd`,
  `operating_income_usd`, `gross_profit_usd`, `total_assets_usd`,
  `total_liabilities_usd`, `stockholders_equity_usd` and `cash_usd`, converted
  at the fiscal-year-end FX rate. Previously VI read the original-currency
  values, corrupting P/E, P/B and FCF yield for non-USD filers (SAN EUR,
  BTI GBP).
- **`[MIXED-CURRENCY]` badge**: tickers whose filing currency is not USD show
  an orange badge in the CLI (scorecard/rank/backtest) and a chip in the UI;
  the scorecard adds a caption. `currency = NULL` means "assumed USD" and
  never triggers the badge. The backtest summary also reports how many
  signals belong to mixed-currency filers.
- `list_years` converts non-USD rows to their `*_usd` values; US rows keep the
  raw normalized USD history so the long-run backtest stays comparable with
  pre-v0.33 runs. `get_best_available` (scorecard/ranking/DCF) overlays the
  core USD fields for every ticker.

### Measured
- SAN FY2024: net income **€13.744B → $14.279B** (1.0389 USD/EUR at
  2024-12-31); total assets €1.837T → $1.909T.
- BTI FY2024: net income **£3.181B → $3.986B** (1.2529 USD/GBP).
- TTE, AZN, SHEL, AAPL: USD, `*_usd` identical to the original values.
- Backtest Buffett classic 10y/400: **22.14% CAGR / 1.49 Sharpe** (v0.32.1
  audit: 23.76% / 1.53). The 400-ticker sample contains **0 mixed-currency
  filers**, so the difference is price/data drift, not the USD conversion.
- Backtest Graham 5y/400: **4.24% / 0.50** (was 4.2% / 0.50).

### Notes
- **Breaking dependency: FDB 0.3.0+ required.** VI 0.33 with FDB 0.2.x will
  fail because `core_financials.*_usd` does not exist.
- 10,521 `core_financials` rows have a non-USD currency (1,919,437 facts).
- A non-USD row with no FX rate is cleared to `None`, never mixed with the
  original value.
- `balance_effective` is not read by VI anymore; the repository derives the
  USD liabilities from `core_financials` directly.

## [0.32.1] - 2026-11-11

### Security
- **Path injection in the price cache**: `PriceService` built cache
  filenames from the raw, user-controlled ticker. A crafted ticker such as
  `../../etc/passwd` could escape `data/price_cache/`. The cache key is now a
  SHA-256 digest of the normalized ticker, so the tainted string never
  reaches a filesystem path. CodeQL `py/path-injection` alerts: **4 high → 0
  open**. Tests cover traversal payloads, determinism, per-ticker separation
  and the empty-ticker case.

### Documentation
- `docs/backtesting_design.md`: added the 2026-11-11 audit (12 Q&A on price
  sourcing, adjusted close, ADR currency, fiscal-year-end fallback, failure
  behaviour, holdings, rebalancing and the opportunity set), and corrected
  the portfolio formula to tier-weighted.
- `docs/methodology_expansion_summary.md`: corrected the backtest table.
  `buffett_clark` and `marks` were reported at 2021–2024 / 100 tickers;
  the comparable 10y/400 numbers are **15.93% / 1.07** and **15.15% /
  1.39** (not -2.6% / 23.4%).
- `docs/security_review_2026-11-11.md`: CodeQL/Dependabot status.

### Notes
- **v0.32.0 does NOT include the security fix. Use v0.32.1 or later.**
- **ADR currency bug**: SAN reports in EUR and BTI in GBP, while their NYSE
  ADR prices are USD; VI's normalized `currency` is hardcoded to USD, so
  their valuation ratios mix currencies. This is documented (not fixed here);
  the FDB 0.3.0 currency normalization is a separate session.
- Mobile Dependabot alerts (`zod`, `glob`, `deepmerge`) remain in
  `mobile/package-lock.json`; they are transitive build/dev tooling, not the
  Python backend or the app bundle. Follow-up in a dedicated mobile upgrade
  session.

## [0.32.0] - 2026-11-11

### Added
- **`marks` deep expansion (4 → 17 rules)**: 13 checks across valuation,
  quality, risk control and company-level cycle position. The net-debt/EBITDA
  > 4× survival override still forces AVOID after the weighted verdict.
- **`greenblatt` weighted overlay (3 → 15 rules)**: the Magic Formula ranking
  remains the primary input; the old percentile cut is replaced by a
  transparent overlay (top 50/100 ranking, ROC/EY decomposition, quality).
- `docs/methodology_expansion_summary.md`: consolidated view of all eight
  methodologies, book availability, distributions, backtests and deferred
  rules.
- `docs/marks_rules.md`, `docs/greenblatt_rules.md`.

### Measured (SP500, one-pass base verdicts, 2026-11-11)
| Methodology | BUY | WATCH | HOLD | AVOID | N/A | INSUFFICIENT |
|---|---:|---:|---:|---:|---:|---:|
| `graham` | 0 | 3 | 95 | 310 | 71 | 21 |
| `graham_dodd` | 0 | 0 | 22 | 363 | 71 | 44 |
| `buffett_classic` | 9 | 62 | 178 | 152 | 71 | 28 |
| `buffett_clark` | 4 | 48 | 109 | 173 | 71 | 95 |
| `fisher_quantitative_subset` | 12 | 77 | 142 | 160 | 71 | 38 |
| `lynch_garp` | 1 | 21 | 107 | 264 | 71 | 36 |
| `marks` | 3 | 54 | 185 | 170 | 71 | 17 |
| `greenblatt` | 3 | 4 | 187 | 63 | 99 | 144 |

### Backtests (PoC, 2021–2024, 100-ticker sample)
| Methodology | CAGR | Sharpe | Opportunity set |
|---|---:|---:|---:|
| `buffett_clark` | -2.6% | -0.58 | 8.7% |
| `lynch_garp` | 0.9% | 0.20 | 8.7% |
| `graham_dodd` | 0.0% (all cash) | — | 8.7% |
| `fisher_quantitative_subset` | 16.1% | 0.78 | 8.7% |
| `marks` | 23.4% | 0.89 | 8.7% |
| `greenblatt` | — | — | excluded (look-ahead) |

The long-run baselines remain Graham 4.2% CAGR / 0.50 Sharpe (5y/400, v0.26.0)
and Buffett classic 23.8% CAGR / 1.53 Sharpe (10y/400, v0.27.1).

### Tests
- **2948 unit tests passed / 2 skipped** (2819 at v0.29.0; +129), 125 API
  tests, ruff 0/0, theme 26/4.
- 121 new rule tests across the six expanded methodologies; the existing
  methodology tests were adapted to the weighted semantics.

### Notes
- Four releases complete the programme: v0.29.0 (books + Graham/Buffett
  alignment), v0.30.0 (buffett_clark + lynch), v0.31.0 (graham_dodd +
  fisher), v0.32.0 (marks + greenblatt).
- Book availability: *The Intelligent Investor*, *Security Analysis*,
  *Common Stocks and Uncommon Profits* and the Buffett/Clark financial-
  statements book were available and cited by page where the notes support
  it. *The Warren Buffett Way*, *One Up on Wall Street*/*Beating the Street*,
  *The Most Important Thing* and *The Little Book That Beats the Market*
  were not found; their rules are explicit public-knowledge approximations.
- Deferred rules and the specialized bank/REIT analyzers are tracked in
  `docs/methodology_expansion_summary.md` and `docs/backlog.md`.

## [0.31.0] - 2026-11-11

### Added
- **`graham_dodd` deep expansion (5 → 26 rules)**: 21 checks from *Security
  Analysis* (1934) across net-net/NCAV, balance-sheet quality, earnings
  power (including EPV), asset value and margin of safety. Weight 0 for the
  report-only qualitative rule; pages 5, 38/41, 101 and 230 are cited where
  the curated notes support them.
- **`fisher_quantitative_subset` deep expansion (4 → 17 rules)**: 13 new
  checks across growth potential, profitability, cost efficiency and capital
  discipline. The 11 qualitative/scuttlebutt points stay deferred and are
  documented in `docs/fisher_rules.md`.
- `docs/graham_dodd_rules.md` and `docs/fisher_rules.md` with full rule
  tables, weights, sources and distributions.

### Measured (SP500, one-pass base verdicts)
- `graham_dodd`: **0 BUY / 0 WATCH / 22 HOLD / 363 AVOID / 71 N/A /
  44 INSUFFICIENT**. The strictness is deliberate; the book's net-net and
  2/3 NCAV tests rarely trigger on modern large caps.
- `fisher_quantitative_subset`: **12 BUY / 77 WATCH / 142 HOLD / 160 AVOID /
  71 N/A / 38 INSUFFICIENT**.

### Notes
- *Security Analysis* was available and is cited by page where supported;
  Fisher's *Common Stocks and Uncommon Profits* was available and cited.
- The Fisher framework remains a quantitative subset by design.
- Backtests are consolidated in v0.32.0.

## [0.30.0] - 2026-11-11

### Added
- **`buffett_clark` deep expansion (7 → 23 rules)**: 16 new checks from
  *Warren Buffett and the Interpretation of Financial Statements* (2001)
  across durable advantage, owner earnings, valuation and growth. Critical
  rules (×2): ROIC current/5y and the DCF margin of safety. The seven
  original statement-signature rules are kept and weighted.
- **`lynch_garp` deep expansion (5 → 24 rules)**: 19 new checks across core
  GARP, financial health, valuation and the six Lynch categories. The
  category-specific block only enters the score for the ticker's own
  category; the slow-grower/stalwart/fast-grower/cyclical/turnaround/
  asset-play classifier is unchanged.
- `docs/buffett_clark_rules.md` and `docs/lynch_garp_rules.md` with the full
  rule tables, weights, sources and measured distributions.

### Measured (SP500, one-pass base verdicts)
- `buffett_clark`: **4 BUY / 48 WATCH / 109 HOLD / 173 AVOID / 71 N/A /
  95 INSUFFICIENT**. The high INSUFFICIENT count is data coverage (capex,
  D&A and 10-year history), not an applicability guard.
- `lynch_garp`: **1 BUY / 21 WATCH / 107 HOLD / 264 AVOID / 71 N/A /
  36 INSUFFICIENT**.

### Notes
- The Buffett/Clark book was available and is cited by page where the notes
  support it. *One Up on Wall Street* / *Beating the Street* were not
  available; every Lynch rule is explicitly a public-knowledge
  reconstruction.
- Test count grows by 45 rule tests plus the adapted methodology tests.
- Backtests for the two new frameworks are part of the final consolidation
  (v0.32.0).

## [0.29.0] - 2026-11-11

### Added
- **`docs/books_notes/`**: curated notes and a book-to-methodology map for
  the reference library. Four books were available and extracted: *The
  Intelligent Investor* (Graham), *Security Analysis* (Graham & Dodd),
  *Common Stocks and Uncommon Profits* (Fisher) and *Warren Buffett and the
  Interpretation of Financial Statements* (Buffett/Clark). The full text
  lives in the gitignored `_raw/`; only the notes are versioned.
- Four methodologies whose books were **not found** (*The Warren Buffett
  Way*, *One Up on Wall Street*, *The Most Important Thing*, *The Little
  Book That Beats the Market*) have explicit "public knowledge only" stubs,
  so no citation is invented.

### Changed
- **Graham aligned with *The Intelligent Investor*** (ch. 14, p. 112): the
  debt criterion now follows the book's utility branch (utilities may carry
  up to 2× book equity; industrials keep total debt ≤ working capital).
  Total debt remains a stricter proxy for long-term debt.
- Graham source audit: interest coverage (5×) and the EPS-dispersion test
  are now labelled public-knowledge extensions rather than book criteria;
  the NCAV/net-net rule now cites *Security Analysis* (p. 5) instead of
  *The Intelligent Investor*.
- **Buffett classic source audit**: five rules that claimed a specific
  letter were re-labelled as public approximations (ROIC persistence,
  interest coverage, five-year FCF, net margin, earnings yield). Thresholds,
  weights and the measured distribution are unchanged.

### Measured
- Graham distribution (one-pass SP500, base verdicts): **0 BUY / 3 WATCH /
  95 HOLD / 310 AVOID / 71 N/A / 21 INSUFFICIENT** — unchanged; no utility
  crossed a verdict boundary.
- Buffett classic base distribution: **9 BUY / 62 WATCH / 178 HOLD /
  152 AVOID / 71 N/A / 28 INSUFFICIENT** (the tiered rank splits the BUYs
  into STRONG/BUY).
- Backtests are unchanged by the documentation-only Buffett audit; Graham's
  last measured 5-year run was 4.2% CAGR / 0.50 Sharpe (v0.26.0), and the
  utility branch is exercised in the final consolidation.

### Notes
- This release is the first of four checkpoints; the six remaining
  methodologies are expanded in v0.30.0–v0.32.0.
- Book pages are cited only where the notes support them; everything else is
  explicitly a public-knowledge approximation.

## [0.28.0] - 2026-11-11

### Added
- **Guided interactive menu**: every option in `vi` (no arguments) now asks
  for its inputs with numbered selectors, numeric fields with visible
  defaults and y/n questions, instead of asking for raw CLI flags. No flag
  knowledge is required.
  - **Backtest**: methodology list (greenblatt excluded because the PoC
    cannot backtest it), years (`[5]`), limit (`[400]`) and equal-weight
    (`y/N`).
  - **Rank**: methodology list (or `[c] Combine`), top N (`[20]`) and
    universe (demo / indices / all). Combine asks for 2+ methodologies and
    the AND/OR/weighted strategy.
  - **Screener**: optional methodology+verdict filter, universe and top N.
  - **Analysis**: ticker validation for scorecard (optional JSON), balance
    (years), methodologies, DCF, compare and full report (space-separated
    tickers, optional live prices).
  - **Data**: refresh (facts/prices/both), data status, load (years, force),
    filings (limit) and financial alerts.
  - Portfolio view/performance need no prompts.
- **`[x] Advanced`** on the home screen: type a raw command
  (`backtest --methodology graham --years 10`) for cases outside the guided
  flows.
- **Ticker validation**: `ask_ticker()` checks Financial-DataBase and
  re-prompts on an unknown ticker; a database outage degrades gracefully
  instead of blocking the menu.
- **Clean cancellation**: `q` / `back` at any prompt (or `Ctrl+C` / EOF)
  raises `PromptCancelled`; the menu returns to the previous screen without
  executing anything.
- **Synthwave prompts** (`cli/menu_prompts.py`): cyan bold titles, gold
  numbers, dim visible defaults and pink validation errors, sharing the main
  menu's `--no-color` / `NO_COLOR` handling.

### Changed
- The `Methodology and flags [...]` text prompt is gone. Direct commands
  (`vi backtest --methodology graham --years 10`) are unchanged; the guided
  menu is an alternative layer, not a replacement.
- `vi interactive --help` and the command catalogue describe the guided
  flows and the advanced mode.

### Tests
- 59 new tests: 28 for the prompt helpers (selectors, defaults, ranges,
  validators, cancellation, colour on/off) and 31 end-to-end menu flows
  (one per option plus cancellation, advanced mode and the no-flags
  guarantee). Test count: **2759 → 2818**.

## [0.27.1] - 2026-11-10

### Fixed
- **Batch DCF**: the batch price adapters now expose `get_beta`, so the DCF
  margin-of-safety rule is evaluated in rank, screener, compare and backtest
  instead of silently degrading to `N/A`. Previously the Buffett score in
  those contexts was computed on a subset of rules (the critical DCF rule was
  missing).
- **Quote-summary cache**: `PriceService._info` caches the whole Yahoo
  `.info` dict for the TTL, so `get_market_cap()` + `get_beta()` share one
  network request per ticker instead of issuing two.
- `BatchPriceContext` (new, `backend/services/price_adapter.py`) centralizes
  the price/market-cap/beta surface for batch callers. The backtest passes
  `beta=None` on purpose (no point-in-time beta; the DCF uses its documented
  1.0 fallback, avoiding look-ahead).
- The backtest legend now says `N/A: banks/insurers` (REITs are scored and
  flagged `[REIT]`).

### Measured
- **Buffett backtest** (`buffett_classic --years 10 --limit 400`,
  2015–2024, 392 evaluated): **CAGR 23.8% / Sharpe 1.53** (before, with the
  DCF rule N/A: 13.8% / 1.09). Opportunity set 15.2%, SPY 14.7%. The
  activated rule makes the basket smaller and more valuation-driven; the
  PoC has no dividends, costs or survivorship correction.
- **Buffett rank distribution** (SP500): 8 STRONG_BUY / 0 BUY / 63 WATCH /
  177 HOLD / 153 AVOID / 71 N/A / 28 INSUFFICIENT (before: 12 / 9 / 73 /
  150 / 148 / 71 / 37). The fix changed 84 verdicts (75 downgrades) and
  moved 9 unique tickers out of INSUFFICIENT_DATA; across the backtest
  2016–2024 signal-years it removed ~142 INSUFFICIENT rows.
- REITs (28) with the DCF active: 6 HOLD / 17 AVOID / 5 INSUFFICIENT
  (was 2 / 12 / 14). Banks (71) remain N/A.
- **Graham is unchanged**: its methodology has no DCF rule, so its backtest
  stays at the v0.26.0 4.2% CAGR / 0.50 Sharpe.

### Tests
- 8 new tests: batch adapter surface, DCF rule active with a beta and with
  the 1.0 fallback, backtest context, legacy-adapter regression guard, and
  the shared `.info` cache (one request for market cap + beta).
- Test count: **2751 → 2759**.

## [0.27.0] - 2026-11-10

### Changed
- **REIT policy (product change)**: REITs are now scored by all
  methodologies and by the scorecard with the standard industrial rules,
  instead of returning `N/A` on the six dimensions (v0.23.0 behaviour). The
  user decides whether the score is meaningful; every surface shows a visible
  `[REIT]` badge, and the scorecard adds "REIT — scoring uses standard
  industrial rules; FFO considerations may apply". Banks and insurers keep
  their structural `N/A`.
- **`is_reit()` fix**: the classification is now industry-first ("REIT" in
  the industry, or a Real Estate sector without an industry). Real-estate
  services firms (CBRE, CSGP) are operating companies, not REITs, and keep a
  normal scorecard.

### Added
- **`[BANK]` badge**: banks/insurers keep the `N/A` scorecard but now carry a
  purple `[BANK]` badge plus a "specialized analysis planned" note. The badge
  is visible in the scorecard, rank, backtest JSON and the UI.
- **`MethodologyResult.flags`**: `{"reit"}`, `{"bank"}` (set centrally from
  the latest fundamentals), exposed as `overall_flags` in the scorecard JSON
  and `flags` in every methodology payload, rank row and backtest signal.
- **Buffett deep expansion**: `buffett_classic` goes from the wrapped
  4-pillar engine to **20 explicit rules** across moat, financial strength,
  earnings quality, capital allocation, valuation and management. Weighted
  scoring matches Graham v0.26.0: BUY ≥ 0.85, WATCH ≥ 0.70, HOLD ≥ 0.50,
  else AVOID; >30% missing weight returns INSUFFICIENT_DATA. Critical rules
  (×2): ROIC current + 10-year persistence, positive FCF (5y), net margin
  ≥ 10%, no dilution (5y) and DCF margin of safety ≥ 20%. Insider ownership
  and R&D intensity are informational (weight 0).
- New Buffett rules: gross-margin stability, operating-margin trend, pricing
  power, interest coverage ≥ 10×, current ratio ≥ 1.5, FCF conversion ≥ 80%,
  5-year EPS consistency, owner earnings (NI + D&A − capex proxy), buybacks
  in 3 of 5 years, earnings yield ≥ 5%, P/E ≤ 20 and DCF margin ≥ 20%.
- **Specialized analyzers backlog**: bank (NIM, CET1, loan book) and REIT
  (FFO/AFFO, occupancy) analyzers documented in `docs/backlog.md` for
  v0.28+; the v0.27.0 badges are their prerequisites.

### Measured
- Buffett distribution on the S&P 500 (2026-11-10): **12 STRONG_BUY /
  9 BUY / 73 WATCH / 150 HOLD / 148 AVOID / 71 N/A (banks) / 37
  INSUFFICIENT_DATA** — 21 positives (4.2%). No forced BUYs; the three
  valuation rules are what hold the market back.
- REITs (28): 2 HOLD, 12 AVOID, 14 INSUFFICIENT_DATA, 0 positive. The
  INSUFFICIENT share comes from the unclassified REIT balance sheet (the
  FFO analyzer is the v0.28+ fix), not from an N/A guard.
- AAPL WATCH 73.91 (moat/FCF/capital allocation pass; valuation fails at
  ~52× earnings). KO HOLD 58.33 (1.27× debt/equity, 8.3× coverage, 40% FCF
  conversion, ~36× earnings). Keeping KO at HOLD is the honest result of the
  no-forced-verdict policy.
- Backtest `buffett_classic --years 10 --limit 400` (2015–2024): portfolio
  **CAGR 13.8% / Sharpe 1.09** vs the v0.24.0 baseline 14.1% / 1.22;
  opportunity set 15.2%, SPY 14.7%.
- Scorecard: VICI is scored (overall Mixed, `[REIT]`), JPM stays `N/A` with
  `[BANK]`; CBRE/CSGP are no longer classified as REITs.

### Documentation
- `docs/buffett_rules.md` (new): 20-rule table, weights, sources, measured
  distribution, backtest and deferred rules.
- `docs/scoring_methodology.md`: company-type policy (REIT scored + badge,
  banks N/A + badge).
- `docs/backlog.md`: dedicated bank/REIT analyzers and the remaining six
  methodology expansions.

### Notes
- The menu is unchanged.
- Only `buffett_classic` was expanded in this release; the other six
  methodologies keep their rules.
- Test count: **2711 → 2751**.

## [0.26.0] - 2026-11-10

### Added
- **Synthwave interactive menu**: `vi` without arguments now opens an 80s
  trading-terminal menu with ANSI-256 neon colors (cyan, pink, gold), heavy
  box drawing and a compact VALUE INVESTING header. The home screen shows
  three categories (~22 lines) instead of the previous 19-route flat list:
  Analysis, Ranking & screening, and Portfolio · Data · Backtesting.
  Submenus of 5-8 options; `[1-9]` selects, `h` returns home, `s` searches,
  `?` opens the grouped help, `q` quits. `--no-color`, `NO_COLOR` and a
  non-TTY stdout fall back to ASCII borders with no ANSI. The ranking entry
  defaults to `--by graham --universe sp500 --top 20`.
- **Graham deep expansion**: from 8 criteria to **22 weighted rules** across
  six categories (Financial Strength, Earnings Quality, Valuation, Growth,
  Dividends, Margin of Safety). New checks: debt/equity, interest coverage,
  positive working capital, positive 10-year earnings, EPS stability, 3-year
  net-income growth, positive EPS, Graham Number, enterprising P/E ≤ 10
  (informational), revenue CAGR vs 3% inflation, payout ratio, no dividend
  suspension, price vs 2/3 EPV (9% fixed discount) and NCAV vs 1.5× price.
  Sources and weights are documented in `docs/graham_rules.md`.
- **Weighted Graham score**: `Σ passed weight / Σ evaluable weight` with
  thresholds BUY ≥ 0.85, WATCH ≥ 0.70, HOLD ≥ 0.50, else AVOID; >30% of the
  weighted rules missing data returns INSUFFICIENT_DATA. The base verdict
  feeds the v0.24 demote-only tiers unchanged.

### Changed
- Graham distribution on the S&P 500 (2026-11-10): **0 BUY / 3 WATCH /
  95 HOLD / 310 AVOID / 71 N/A / 21 INSUFFICIENT** (before: 0 / 2 / 54 /
  419 / 71 / 8). The three WATCH names are VICI (84.2), LEN (80.0) and SMCI
  (77.3); no company clears the 0.85 BUY line in the current market. That is
  the honest result, not a forced positive.
- Backtest (`graham --years 5 --limit 400`): one 2022 STRONG_BUY, portfolio
  CAGR 4.2% vs opportunity set 21.2% and SPY 14.3% (mostly cash). The 2021-22
  INSUFFICIENT counts are visible in the breakdown because the deep rules
  need history/EBIT/current-split data that older years do not always carry.

### Documentation
- `docs/graham_rules.md` (new): all 22 rules, weights, sources, distribution
  and deferred rules.
- `docs/backlog.md`: one-methodology-per-session plan for the remaining seven
  methodologies (buffett_classic, buffett_clark, lynch_garp, graham_dodd,
  fisher, marks, greenblatt) and the Graham rules that require a data-pipeline
  change (separate long-term debt tag, full 20-year history, dynamic-WACC EPV,
  insider/management quality, true net-net NCAV).

### Notes
- Only Graham was expanded in this release; the other seven methodologies
  keep their current rules.
- `vi analyze-graham` now prints ~22 rules with their category/weight and the
  weighted verdict; the JSON contract (`verdict`, `score`, `tier`) is
  unchanged.
- Test count: **2697 → 2711**.

## [0.25.0] - 2026-11-10

### Added
- **Categorized interactive menu**: `vi` without arguments now groups its
  19 routes by area (Analysis, Ranking & screening, Portfolio, Data &
  refresh, Backtesting) and adds a Help section. `?` prints the grouped
  command catalog, `s` searches it and `q` quits. The ranking entry
  defaults to `--by graham --universe sp500 --top 20`; scorecard, balance,
  DCF, compare, consensus ranking, data status, load-data and backtest are
  reachable from the menu.
- **`vi help <command>`**: alias of `vi <command> --help`.
- **`vi help --search <query>`**: search over command names, keywords and
  descriptions, top 5 with an example (e.g. `vi help --search methodology`
  returns methodologies, compare-methodologies, rank, backtest, screener).
- **Unknown-command suggestions**: `vi top` -> "Did you mean 'vi rank'?";
  intent aliases also cover balance/valuation/scores/menu.
- **Common tasks table** in `docs/cli_reference.md`: "What do you want to
  do?" -> command (top 20 by methodology, balance, scorecard, compare,
  refresh, backtest, consensus, screener by verdict, portfolio, data status,
  filings). Both READMEs link to the reference and mention the search.
- **Price retry and disk cache**: yfinance calls are paced
  (`MIN_REQUEST_INTERVAL=1s`), retried up to 3 times with exponential
  backoff + jitter (no retry for 401), and historical prices are cached in
  the gitignored `data/price_cache/`. Recent ranges expire after one day.

### Changed
- `vi --help` now ends with a Common tasks block and the categorized command
  list instead of only the alphabetical subparser dump.
- `vi rank` without `--by`/`--combine` prints the canonical example
  (`vi rank --by graham --top 20`) instead of a bare argparse error; its
  `--help` includes executable examples.
- The `.info` snapshot path keeps its own 3-attempt/abort policy, so a 429
  during a large stage still aborts the stage instead of retrying every
  ticker.

### Fixed
- `vi refresh` reports `Yahoo rate-limited (429). Retry later or cache.`
  when the retries are exhausted, instead of the generic "price
  unavailable".
- yfinance's "Crumb fetch rate-limited (HTTP 429)" warning is hidden from
  normal output (`PRICE_YF_VERBOSE=1` restores it).

### Measured
- Repeated `vi backtest --methodology graham --years 5`: 38 s first run
  (fills the cache) -> 7-8 s second run (<20%).
- Test count: **2678 → 2697**.

## [0.24.0] - 2026-11-07

### Added
- **BUY tiers (demote-only)**: methodology verdicts now include
  `STRONG_BUY` (top 3% of the scored universe, ranked by score), `BUY`
  (3-10%) and `WEAK_BUY` (10-15%). BUYs outside the top 15% are demoted to
  `WATCH`/`HOLD`/`AVOID`. The rule's verdict is the ceiling: `WATCH`/`HOLD`/
  `AVOID` are never promoted, so a rule rejection stays a rejection.
  Universes under 50 scored companies fall back to absolute cut-offs
  (≥80/60/50/40/30). A BUY without a numeric score stays `BUY` with
  `tier=None`.
- **Tier-weighted backtest**: `vi backtest` weights `STRONG_BUY` 60%,
  `BUY` 30% and `WEAK_BUY` 10%, normalized to the tiers present that year
  (BUY+WEAK → 75/25, STRONG+BUY → 66.7/33.3, one tier → 100%).
  `--equal-weight` restores the legacy equal-weight behaviour.
- `is_positive(verdict)` helper grouping the three positive tiers for
  backwards-compatible "buy signal" checks.

### Changed
- Verdict distribution on the S&P 500 with `buffett_classic`: **150 BUY
  (30.1%) → 65 positive** (13 STRONG_BUY + 30 BUY + 22 WEAK_BUY, 15.2%).
  Graham, Graham & Dodd and Marks keep **0 positive** because their rules
  reject the universe; those verdicts are never promoted.
- `vi rank` shows a **Tier** column and adds `--positive-only`; the JSON
  carries `tier` (and keeps `verdict`).
- `vi scorecard --json` includes `tier` on every methodology.
- Consensus `buy_count` aggregates all three tiers via `is_positive`
  (pre-v0.24 consensus files stay compatible).
- UI ticks/chips use tier colours (gold STRONG_BUY, cyan BUY, dim cyan
  WEAK_BUY); the consensus summary lists the new labels.
- The screener's `--methodology NAME:VERDICT` filter applies the
  single-ticker absolute fallback, so `buffett_classic:BUY` matches the
  tiered verdict.

### Notes
- **Demote-only semantics**: a high score never promotes a WATCH/HOLD/AVOID
  into a buy. This preserves each methodology's own criteria.
- **Backwards compatibility**: the `verdict` field is preserved. Code that
  checked `verdict == "BUY"` should migrate to `is_positive(verdict)` to
  match every positive tier.
- **BUY without score** (e.g. some Lynch results) stays `BUY` with
  `tier=None`; the backtest counts it with BUY weight (30%).
- **Historical backtests are not comparable** after this release; re-run
  `vi backtest` (use `--equal-weight` to reproduce the pre-v0.24
  behaviour).
- Measured backtest (`buffett_classic`, 10 years, limit 400): tier-weighted
  CAGR 14.1% / Sharpe 1.22 vs legacy equal 14.2% / 1.20; opportunity set
  15.2%, SPY 14.7%.
- Test count: **2661 → 2678**.

## [0.23.0] - 2026-11-07

### Fixed
- **Fisher aggregation (C4a-2)**: rules whose line item does not exist in the
  business model (R&D in a low-R&D sector, gross margin in a REIT) return
  `NOT_APPLICABLE` instead of `INSUFFICIENT_DATA` and are excluded from the
  verdict denominator. The verdict aggregates on applicable rules: <50%
  applicable → N/A, no scorable rule → INSUFFICIENT, any FAIL → AVOID, BUY
  only when every applicable rule passed and none is missing. A single scored
  rule is not enough evidence. Summary reasons report
  "N not applicable, M insufficient, K scored". TTE moves from
  INSUFFICIENT_DATA to AVOID (the R&D failure is the only scored rule).
- **DCF reason field**: every `INSUFFICIENT_DATA` DCF now carries a one-line
  `reason` (FCF history, negative FCF, DDM history, bank without a dividend
  stream, REIT without FFO, missing terminal input, missing shares/price).
  Rendered by `vi dcf` ("Verdict: INSUFFICIENT_DATA — <reason>"), included in
  the new `vi dcf --json` payload and shown by the Streamlit DCF panel.
- **Greenblatt out-of-universe**: tickers outside the S&P 500 ranking universe
  return N/A with the canonical reason "ticker not in ranking universe
  (SP500)". An in-universe ticker missing from the latest ranking (PCAR)
  returns INSUFFICIENT with "Regenerate it with
  scripts/compute_greenblatt_rankings.py", so a stale ranking is not mistaken
  for an N/A company.
- **Screener performance**: the screener now reuses the persistent
  `AnalysisCache` that single-ticker commands use, instead of re-reading the
  same normalized fundamentals on every run; the Streamlit methodology
  enrichment is cached for 5 minutes. Measured: two consecutive screens of
  AAPL/MSFT hit the cache for every ticker (hits 2 → 4, misses 0).

### Added
- **`vi screener --methodology NAME:VERDICT`**: keeps only tickers whose
  methodology verdict matches (e.g. `graham:BUY`, `lynch:WATCH`). Repeatable
  with AND semantics:
  `--methodology graham:BUY --methodology lynch:BUY`. Methodology names,
  aliases (lynch → lynch_garp) and verdicts are validated; the flag cannot be
  combined with the Buffett quality engine.

### Documentation
- `docs/data_gaps_investigation.md` and `docs/fdb_tickets.md`: PCAR
  (unclassified balance sheet, restricted-inclusive cash only) and BRUN
  (1-2 years of history) documented as residual data gaps.
- `docs/greenblatt_pipeline.md`: explicit `EnvironmentFile=` systemd how-to
  and the log check for the PostgreSQL fallback.
- `docs/backlog.md`: closed vs deferred table. The screener UX redesign needs
  a human-approved mockup (v0.24+); the research-grade backtest requires
  historical universe, costs and rebalancing (v0.24+).
- `docs/insufficient_data_analysis.md`: final state after v0.23.0.

### Measured
- INSUFFICIENT_DATA on the 30-ticker audit set: **43 → 40**
  (dimensions 12 → 12, methodology verdicts 17 → 16, DCF 14 → 12 measured;
  the DCF count is price-dependent and every remaining one has a reason).
- Fisher `INSUFFICIENT_DATA`: **4 → 3**.
- DCF reasons at measurement: 7 insufficient FCF history, 2 negative FCF,
  1 short DDM history, 1 bank without dividends, 1 REIT without FFO.
- Test count: **2624 → 2655**.

### Notes
- "Screener is slow" was partly the missing cache and partly the old default
  SEC refresh (already opt-in since v0.20.2). The UX redesign is out of scope
  until a mockup is approved.
- No Financial-DataBase writes: the new queries and the backtest are
  read-only.

## [0.22.0] - 2026-11-07

### Added
- **Peers tab** (Streamlit Analysis): a radar and a dimension matrix with the
  six scorecard dimensions of the company and up to five same-sector peers.
  The subject is highlighted in neon cyan; peers use the synthwave accents;
  missing scores stay gaps, never 0.
- **`PeerComparisonService`**: same-sector peers (industry fallback) ordered
  by Yahoo market cap (USD, on demand, never persisted) because
  `core_financials.total_assets` is reported in the filing currency. Banks,
  insurers and REITs are skipped (their dimensions are N/A).
- **`LookupsMixin.list_peer_tickers`**: one read-only metadata query over
  `company_listings` + `companies`.
- **Methodology backtesting PoC** (`vi backtest --methodology NAME --years N`)
  and `scripts/backtest_methodologies.py`: re-evaluates each book methodology
  at every fiscal-year end with only the fundamentals known then, holds the
  BUY set equal-weighted for one year, and reports CAGR, equal-weight
  benchmark, hit rate, Sharpe (no risk-free rate) and per-year rows.
  Results go to `data/backtest/` (git-ignored).
- **`docs/circle_chart_design.md`**: radar-of-peers decision, ASCII mockup,
  selection rule and non-goals.
- **`docs/backtesting_design.md`**: metric definitions, data sources and the
  explicit limitations (price return only, survivorship, restatements,
  annual granularity, no costs, Greenblatt excluded).

### Changed
- The methodology backtest universe sample is evenly spaced across the sorted
  tickers (`--limit`), not the first N alphabetically, so the PoC does not
  over-represent A-tickers.

### Notes
- Greenblatt is not historically backtestable: its verdict reads the current
  point-in-time ranking file, so using it for past years would be look-ahead.
- The backtest is a PoC, **not research-grade**. A research-grade version
  (point-in-time fundamentals, delisted prices, dividends, monthly rebalancing)
  is recorded in `docs/backlog.md`.
- No Financial-DataBase writes: every new query is read-only.
- Test count: **2607 → 2624**.

## [0.21.0] - 2026-11-07

### Added
- **Evolution tab** (Streamlit Analysis): eight 10-year charts over the
  canonical `core_financials` fields (revenue, net income, operating income,
  gross profit, total assets, total liabilities, equity, cash), USD billions,
  per-field synthwave colours. Missing years are shown as gaps, never
  invented; fewer than two non-null observations render "insufficient
  history".
- **`get_financial_timeseries`** (`FinancialDatabaseRepository`): windowed
  10-year series deduplicated per fiscal year by the latest `period_end`;
  accepts a ticker (or a company UUID).
- **Interactive menu**: `vi` with no arguments now opens the one-level menu
  (analyze, refresh, rank, portfolio, consensus, screener, filings, alerts).
  `vi --help` still prints the full usage.
- **Sector and industry in `vi company`**: both fields are printed from
  Financial-DataBase metadata via the new `get_company_sector` /
  `get_company_industry` lookups.

### Changed
- **C1-M concept mapping**: IFRS current asset/liability splits and net PP&E
  (`CurrentAssets`, `CurrentLiabilities`, `PropertyPlantAndEquipment`), the
  ROU-inclusive PP&E variants (TotalEnergies, AT&T, AMT, APA), oil-and-gas
  producing properties (APA), IFRS borrowings, and IFRS pretax/tax/finance
  costs. A net-PPE concept priority keeps a residual surface PP&E line from
  outranking producing properties.
- **EBIT fallback**: when no operating-income tag is filed, EBIT is rebuilt
  from pretax income + interest (pretax alone without interest, then net
  income + tax + interest). Fixes JNJ, ADM, PCAR and TotalEnergies.
- **Cash-flow mappings**: Verizon network capex
  (`PaymentsToAcquireOtherProductiveAssets`) and TD Bank dividends
  (`DividendsPaidClassifiedAsFinancingActivities`).
- **Banks, insurers, capital-markets firms and REITs** now return `N/A` on
  all six scorecard dimensions, with a visible reason, instead of a
  misleading 0-10 score. Payment networks and asset managers (V, MA, BLK)
  and utilities (DUK, NEE) keep the standard scorecard. Overall becomes
  `N/A` when every dimension is `N/A`.
- **Greenblatt**: REITs and tickers outside the S&P 500 ranking universe
  return `N/A` with an explicit reason instead of `INSUFFICIENT_DATA`.
- **Greenblatt ranking regenerated** (2026-11-06, 386 companies, was 284).

### Fixed
- **T-view slots and labels** for the new IFRS/ROU/oil-and-gas balance
  concepts, so the UI can place them instead of hiding them as orphans.
- **APA return on capital** no longer uses a 146M residual PP&E line
  (ROC 2114%); it now uses 12.5B of producing properties (ROC 24.6%).
- **ACN Greenblatt**: resolved by the regenerated ranking (WATCH, ROC 101.4%).

### Measured
- INSUFFICIENT_DATA on the 30-ticker audit set: **85 → 43**
  (dimensions 34 → 12, methodology verdicts 37 → 17, DCF unchanged at 14).
- Greenblatt `INSUFFICIENT_DATA`: **15 → 1** (PCAR, unclassified balance
  sheet, documented). N/A methodology verdicts: 56 → 66.
- Test count: **2579 → 2607**.

### Documentation
- `docs/insufficient_data_analysis.md`: C1-M and C4b sections, company-category
  note, measured deltas.
- `docs/scorecard_design.md`: N/A status, company-type guard and the
  `reason` field in the dimension contract.
- READMEs: `vi` with no arguments opens the menu.

### Notes
- PCAR keeps `INSUFFICIENT_DATA` for Greenblatt: its balance sheet is
  unclassified (large finance subsidiary), so net working capital cannot be
  computed. RACE files no `CurrentLiabilities` for the same reason and is N/A
  by universe.
- BRUN (5 of the remaining 12 dimensions) is early-stage with almost no
  history.
- Prices remain on-demand from Yahoo, never persisted.

## [0.20.3] - 2026-11-06

### Added
- **T-view hierarchical sections** (CLI + UI): the balance sheet now
  shows CURRENT ASSETS / NON-CURRENT ASSETS / CURRENT LIABILITIES /
  NON-CURRENT LIABILITIES / SHAREHOLDERS' EQUITY as distinct sections
  with per-section subtotals, always visible in the UI. JSON output
  (`vi financials --json`) unchanged.
- **`vi refresh <ticker>`**: re-fetches SEC facts and Yahoo price for a
  single ticker. Supports `--facts-only`, `--prices-only`, `--json`.
  Exit codes: 0 (all OK), 1 (partial), 2 (single-domain failure).
  Prices are fetched on-demand and are not persisted to FDB.
- **Refresh button** in Streamlit Analysis page: triggers
  `refresh_ticker`, clears cache, reruns.
- **N/A state** in scorecard rules: rules that do not apply (e.g.
  current_ratio for banks) return N/A instead of INSUFFICIENT. N/A is
  excluded from the dimension denominator.

### Changed
- **Fiscal window** anchored on `effective_year` (Assets + Equity in
  `core_financials`) instead of `MAX(fiscal_year)`. The "10 years ago"
  check now fetches 11 rows for methodologies. Fixes **8 of 8** Fisher
  dilution cases that were INSUFFICIENT due to the FY2026 stray bucket
  (including AMT, whose FY2015 row becomes available with the anchored
  window).
- **`current_ratio`** is now computed from normalized `current_assets` /
  `current_liabilities` for non-banks; returns N/A for financials
  (previously hardcoded INSUFFICIENT in 30/30 tickers).

### Fixed
- **Greenblatt safety guard**: the weekly ranking job no longer
  overwrites a valid ranking with an empty one. If the run produces 0
  rankings (Yahoo DNSError), the payload is written to
  `greenblatt_<date>.failed.json` and the job exits non-zero, preserving
  the last valid file.
- **Greenblatt ranking regenerated** (2026-11-06, 284 companies ranked):
  8 SP500 tickers (AAPL, MSFT, CAT, CSX, PG, VZ, DUK, NEE) no longer
  return INSUFFICIENT_DATA for this methodology.
- **Display**: historical P/E chart excludes `|P/E| > 100` with caption
  of hidden years; CLI table shows "n.m." when `|net_income| < 1e6`;
  shares neighbor check rejects ×1000 / ×1e6 outliers (COP FY2011, BTI
  FY2019).

### Documentation
- `docs/greenblatt_pipeline.md` (new): pipeline, dependencies,
  safety guard, failure modes, manual regeneration.
- `docs/insufficient_data_analysis.md`: C2 / C4a-1 fixes recorded.
- READMEs: logo at top, `vi refresh` command, T-view section note,
  prices on-demand note. 8 badges preserved, 1 screenshot.

### Measured
- INSUFFICIENT_DATA: **104 → 85** across the 30-ticker audit set
  (34 scorecard dimensions + 37 methodology verdicts + 14 DCF).
- Greenblatt INSUFFICIENT: **23 → 15** overall. 8 SP500 tickers were
  resolved by the regenerated ranking; 14 mapping gaps remain, and 8
  tickers are outside SP500 (7 of them are also in the mapping gaps;
  BJRI is the remaining out-of-universe case).
- `current_ratio` INSUFFICIENT: **30/30 → 9/30**.
- Test count: 2540 → 2579.

### Notes
- C4a-2 (Fisher aggregation) deferred: requires editing
  `backend/methodologies/fisher_quantitative_subset/`.
- C4b (banks/REITs guard): pending product decision.
- C1-M (mapping): 14 Greenblatt M tickers, IFRS splits, VZ capex, TD
  dividends.
- 8 tickers outside SP500 (Russell2000 / Europe): pending
  multi-universe decision.
- PostgreSQL unavailable in the systemd job: environment issue,
  documented, not fixed.

## [0.20.2] - 2026-11-05

### Fixed
- **AUDIT-001**: NCI-inclusive equity
  (`StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest`)
  is now recognized as a subtotal in `ui/balance_map.py`. Fixes equity
  for 7 large caps (JNJ, CAT, T, VZ, CSX, ADM, PG). CLI and UI now
  agree (JNJ: equity 81.5B, delta 0, `derived.equity=false`).
- **AUDIT-002**: `ui/pages/07_methodologies.py` registered in
  `st.navigation`. Methodologies ranking page is now visible in the
  sidebar.
- **AUDIT-004**: The "balanced" chip no longer shows plain "Balanced
  (Δ=0)" when equity is partial (MRX). Now shows "⚠ Balanced (partial
  equity — see caption)".
- **AUDIT-005**: `vi screener` no longer refreshes SEC/Yahoo by default.
  Pass `--refresh` to opt in. `--no-refresh` is deprecated (now the
  default).

### Documentation
- READMEs simplified (424 → 102 lines each). 8 badges preserved, 17
  unused screenshots and GIFs removed from `assets/` (~6 MB). Links to
  historical release notes verified intact.

### Notes
- `financial_facts` and FDB unchanged.
- Test count: 2522 → 2540.
- CI fix: screener refresh help test made portable (no `./vi` wrapper dependency).
- Pending: AUDIT-003 (sparse data banks/IFRS), 006, 007, 008 (low
  severity). Usage notes (`docs/usage_notes.md` Part B) to be filled
  after 1-2 weeks of real use.

## [0.20.1] - 2026-11-04

### Added
- `vi financials <ticker>` — two-section balance view (ASSETS |
  LIABILITIES + EQUITY) with subtotals, totals, balance chip, and
  `*` markers for derived liabilities (PCAR, 345 tickers) and partial
  equity (MRX). Supports `--json`, `--no-color`, `--years`, `--period`.
- `vi rank` — rank tickers by single methodology (`--by graham`) or
  combination (`--combine graham,lynch --strategy and|or|weighted`).
  Supports `--universe`, `--top`, `--include-na`, `--json`. Alias
  `lynch -> lynch_garp`.
- `cli/theme.py` — synthwave ANSI palette (neon cyan, gold, purple,
  pink). Opt-in: only new commands use it; the 40 existing commands
  are unchanged. Respects `--no-color`, `NO_COLOR` and non-TTY stdout.

### JSON contract (`vi financials --json`)
```json
{
  "ticker": "AAPL",
  "fiscal_year": 2025,
  "assets": {
    "current": [{"concept": "...", "label": "...", "value": "..."}],
    "non_current": [],
    "total_current": 0,
    "total_non_current": 0,
    "total": 0
  },
  "liabilities_equity": {
    "current": [],
    "non_current": [],
    "equity": [],
    "total_current": 0,
    "total_non_current": 0,
    "total_equity": 0,
    "total": 0
  },
  "derived": {"liabilities": false, "equity": false},
  "balanced": true,
  "delta": 0.0,
  "balance_sheet": []
}
```

### Documentation
- CLI section in `README.md` and `README.es.md` with examples and an
  abbreviated `vi financials AAPL` capture.

### Notes
- Full side-by-side T-view ASCII layout is deferred to v0.21
  (`# TODO(v0.21)`). The current layout is a flat two-section view with
  line items, subtotals, totals and balance chip.
- `--json` retrofit for the 40 existing commands and
  `vi screen --methodology` are pending.
- Test count: 2498 -> 2522.

## [0.20.0] - 2026-11-04

### Added
- **FDB 0.2.1 integration**: VI reads normalized financial data from
  FDB's `core_financials` MV (8 canonical fields) and
  `financial_facts_normalized` view.
- T-view marks derived values:
  - `*` for derived liabilities (345 tickers; e.g. PCAR).
  - `*` for partial equity (MRX: RetainedEarnings only) with a specific
    caption clarifying that full equity is not reported.

### Changed
- **Effective-year rule** (`analytics.service.effective_year()`):
  requires `total_assets + stockholders_equity` (not `revenue`). MRX
  FY2025 lacks equity → effective year is FY2024. Applies to scorecard,
  screener, ranking and consensus.
- `get_best_available()` merges `core_financials` with normalized fields.
  `fdb_concept_mapping` remains the fallback for ~103 non-canonical
  concepts.
- **Coverage improvement**: 37 large caps (JNJ, CAT, T, VZ, CSX, ADM,
  PG, ...) now have equity via the FDB 0.2.1 NCI alias. VI tickers
  without effective year: **108 → 71**.

### Fixed
- **`methodology_ranking_service` was loading fundamentals from a
  non-existent `get_fundamentals` method**, always returning an empty
  history. Ranking now works via `get_best_available()`. Tests added
  (mock-only; integration test tracked as debt).
- MRX T-view anchors comparative equity by `period_end` to avoid
  bleeding prior-year equity into the selected year.
- MRX equity now uses a specific partial-equity caption instead of the
  generic computed-subtotal note.

### Measured
- Coverage `8/8 canonical fields`: 898 in the VI universe.
- Tickers with derived liabilities: 345.
- Batch `get_core_financials` for 76 tickers: 67-101 ms.
- Unit tests: 2498 (+28 from v0.19.2), 125 API, ruff 0/0.

### Notes
- **Requires FDB >= 0.2.1**. The NCI equity alias was released in FDB
  0.2.1; v0.20.0 depends on it for large-cap coverage.
- `bank_revenue` (FDB 0.2.0) is not yet surfaced in the VI UI.
- MRX equity shows a partial value (RetainedEarnings only); full equity
  is not reported in the filing.
- 71 tickers remain without an effective year (69 without
  `core_financials` rows, BRUN without `total_assets`, SKT without
  balance facts).
- FDB v0.3.0 will split `stockholders_equity_parent` from the
  NCI-inclusive value.

## [0.19.2] - 2026-10-23

### Added
- Demo Financials payloads regenerated for all 76 demo tickers (previously 4). The demo T-view now works for every ticker in the offline bundle and matches the live layout for the key companies.
- `scripts/build_demo_financials.py` extended with Fix-B-aware concept selection (balance rows follow `ui.balance_map` / `BALANCE_MAP`, bucketed via `classify_concept`); generates fixtures for every ticker in `DEMO_TICKERS`.
- New tests `tests/unit/test_demo_financials_payloads.py` cover full demo ticker coverage, ADBE line counts, AAPL layout parity, and payload bucket integrity.
- `docs/data_gaps_investigation.md` documents balance T-view limitations (BDX double-counted deferred tax, 4 FDB-limited tickers APA/APO/ARES/BRK-B, AEE unverified, AAPL commercial-paper trade-off, and 27 tickers that show ≥10 lines but do not balance).

### Changed
- Demo bundle size cap raised from 2 MB to 4 MB (bundle: ~3.88 MB) with documented rationale; fixtures include view payloads, insights and alerts for all 76 tickers.

### Fixed
- T-view opens on the newest fiscal year that actually has filed balance data (Fix E).
- Balance concept map (Fix B): alias resolution by value, zero-vs-non-zero preference, aggregate rendering rules. Banks, insurers, oil & gas, REITs and utilities now render their face lines.

### Notes
- BDX remains a known regression (Δ ≈ −$2.48B) due to a double-counted deferred tax note in FDB aggregates; no containment rule or per-ticker hack added.
- 4 tickers are FDB-limited (APA, APO, ARES, BRK-B); tags exist in filings but are not stored in Financial-DataBase.
- 27 tickers show ≥10 lines per column but the balance chip is honest and reports "does not balance" (documented).

## [0.19.1] - 2026-10-21

### Added

- Radar dimension filter on the Scorecard: multi-select checkboxes to show or
  hide individual radar axes — visual de-cluttering only; the underlying data
  is unchanged. Design options documented in `docs/radar_filter_design.md`.
- Contract test (`tests/unit/test_pipfile_lock_pins.py`) guarding the
  intentionally pinned lock exceptions against re-introducing the previously
  reverted major bumps.

### Changed

- `Pipfile.lock` regenerated from scratch with a reviewed exception pass:
  `pyarrow`, `soupsieve`, `websockets` and `fastapi` keep their previous
  majors on purpose (e.g. `fastapi==0.150.0`); rationale in
  `docs/backlog.md`.
- Lint tooling pinned to `ruff==0.16.4` with its configuration consolidated in
  `pyproject.toml`; codebase formatted to match (568 files).
- `Pipfile` pinned to `python_version = "3.13"` to match CI.
- Streamlit `unsafe_allow_html` calls centralized in a `render_html` helper
  (rendering unchanged, byte-for-byte).
- README screenshots (EN/ES) regenerated from the current UI (11 captures at
  1440x960) and repointed to the canonical `ui_v2_*` set; superseded
  pre-theme PNGs removed and the test badge updated to 2,376.

## [0.19.0] - 2026-10-19

### Added

- English-only UI strings across all Streamlit pages (balance T-view, flat
  financial tables, tooltips, headers).
- Demo bundle expanded from 8 to 76 tickers, with size cap (2 MB) and
  manifest-consistency guardrails in tests.
- STALE classification in `audit_data_quality.py` (companies whose latest FY
  is >15 months old are flagged and excluded from metric comparisons).

### Changed

- `dei:EntityCommonStockSharesOutstanding` used as last-resort fallback in
  share-count mapping; cross-concept scale repair for share counts filed in
  scaled units (e.g. MCD FY2025).
- Audit classifier: weighted-average share counts, bank/REIT revenue,
  segment capex, and derived dividends now classified; stale-fact guard at
  400 days.

### Fixed

- UNCLASSIFIED comparisons in the monthly audit dropped from 43 to 2.
- Bank demo tickers now compute valuation in the scorecard (AFL, AIG, BAC,
  BRK-B).

### Notes

- Two UNCLASSIFIED cases remain by design (TKO dual-class, IBKR revenue
  coverage); documented in `docs/data_gaps_investigation.md`.

## [0.18.1] - 2026-10-17

### Fixed

- Close audit follow-ups and scorecard Phase 3.5 gaps

## [0.18.0] - 2026-10-17

### Added

- Markdown scorecard export and monthly data-quality audit

## [0.17.1] - 2026-10-17

### Fixed

- Peer comparison in the scorecard

## [0.17.0] - 2026-10-15

### Added

- Scorecard radar, four dimension history charts and JSON export

## [0.16.9] - 2026-10-14

### Fixed

- Scorecard tab in Streamlit (text-only)

## [0.16.8] - 2026-10-14

### Fixed

- Scorecard API endpoint and CLI command

## [0.16.7] - 2026-10-14

### Fixed

- Recurring data-sample validation against SEC EDGAR; CI coverage and pyright gates; structured API logs and global error handler; orphan asset cleanup; boot-triggered daily workflow

## [0.16.6] - 2026-10-13

### Fixed

- Re-run mobile APK release after fixing invalid mobile-release.yml

## [0.16.5] - 2026-10-09

### Fixed

- Grant contents:write to the mobile-release workflow


# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.16.4] - 2026-10-09

### Fixed

- Verify automated mobile-release workflow and attach small APK

## [0.16.3] - 2026-10-09

### Fixed

- Fix CI workflow for mobile release

## [0.16.2] - 2026-10-09

### Fixed

- Shrink the mobile APK via release+ABI split and force patched transitive deps

## [0.16.1] - 2026-10-09

### Fixed

- Attach APK to releases, patch mobile CVEs, and merge frontend Dependabot PRs

## [0.16.0] - 2026-10-09

### Added

- Add screener, consensus, search, and portfolio endpoints + mobile screens

## [0.15.0] - 2026-10-08

### Added

- Add financials, filings, statements, sections, and insights endpoints + mobile tabs

## [0.14.0] - 2026-10-08

### Added

- Add company methodologies, DCF, and alerts endpoints + mobile tabs

## [0.13.1] - 2026-10-07

### Fixed

- SCREENER QUALITY PASS: N/A verdict, ratio guards, Lynch sector fallback, split fix, financial subtypes, screener polish

## [0.13.0] - 2026-10-07

### Added

- Rich CLI with colors, spinners, progress bars, and interactive mode

## [0.12.4] - 2026-10-06

### Fixed

- Auto-update badges and add workflow GIFs

## [0.12.3] - 2026-10-06

### Fixed

- Add logo, badges, and refreshed README with screenshots

## [0.12.2] - 2026-10-06

### Fixed

- Inline consensus entry, score-based default sort, and CLI language pass

## [0.12.1] - 2026-10-06

### Fixed

- Fetch prices for consensus and add CLI commands

## [0.12.0] - 2026-10-06

### Added

- Systematic concept coverage fix and consensus screener

## [0.11.2] - 2026-10-06

### Fixed

- Translate UI to English and fix concept mapping for REITs

## [0.11.1] - 2026-10-06

### Fixed

- Clear demo-mode message and English UI strings

## [0.11.0] - 2026-10-05

### Added

- Abbreviate large numbers in UI and pin price/market cap header

## [0.10.3] - 2026-10-05

### Fixed

- Fix complex-number CAGR crash and Streamlit width deprecation

## [0.10.2] - 2026-10-05

### Changed

- Split ui_adapter and financial_database_repository for modularity

## [0.10.1] - 2026-10-05

### Added

- Add deterministic financial alerts in UI sidebar and CLI

## [0.10.0] - 2026-10-05

### Added

- Add Financial Insights panel and refactor for modularity

## [0.9.0] - 2026-10-05

### Added

- Add comprehensive Financials tab with all statement facts per year

## [0.8.1] - 2026-10-02

### Fixed

- Warn when narrative sections incorporate content by reference

## [0.8.0] - 2026-10-02

### Added

- Add Risk Factors and MD&A extraction with UI narrative view

## [0.7.2] - 2026-10-02

### Fixed

- Fix JNJ income statement detection

## [0.7.1] - 2026-10-02

### Fixed

- Add statement type selector to Filings tab UI and 12 demo fixtures

## [0.7.0] - 2026-10-02

### Added

- Add income statement and cash flow extraction with parse cache

## [0.6.0] - 2026-10-02

### Added

- Extract balance sheet from 10-K/10-Q with preview in Filings tab

## [0.5.0] - 2026-10-02

### Added

- Add SEC filings browser with filters and EDGAR links

## [0.4.2] - 2026-09-30

### Fixed

- Add consolidated architecture doc, worked example, and pre-publish checklist

## [0.4.1] - 2026-09-30

### Fixed

- Fix the JSON fallback when no database is available

## [0.4.0] - 2026-09-30

### Added

- Add offline demo mode, terminal GIFs, UI screenshots, and 'Why this project' section

## [0.3.0] - 2026-09-30

### Added

- Add Marks (8th methodology), screener history cap and parallel price warm-up

## [0.2.0] - 2026-09-30

### Added

- Add net income convention, SPAC exclusion, weekly Greenblatt rankings, and shared price prefetch

## [0.1.1] - 2026-09-30

### Fixed

- Fix Python 3.13 compatibility (PEP 758 and self-referential annotations)

## [0.1.0] - 2026-09-30

First public release.

### Added

- Seven book-derived methodologies: Graham (*The Intelligent Investor*),
  Graham & Dodd (*Security Analysis*), Buffett/Clark (*financial statements*),
  Buffett Classic (4-pillar filter), Fisher (quantitative subset), Lynch GARP
  (with company categories) and Greenblatt Magic Formula (cross-sectional,
  weekly rankings).
- DCF valuation module (`not-from-canon`) with four variants: standard, REIT,
  financial (single and two-stage DDM) and hyper-growth.
- Shared `company_type` detection with financial guards across all
  methodologies.
- Financial-DataBase integration: fundamentals from SEC EDGAR, sector
  metadata, and the on-demand targeted refresh (`sec sync <CIK>`).
- Streamlit UI with five pages: Home, Analysis, Screener, Portfolio, Reports.
- Screener with SQL-first filtering, adaptive time estimate, CSV export and
  bounded parallel enrichment.
- Portfolio tracking with buy/sell/exit, PnL, HHI and concentration warnings.
- Daily workflow: universe screening, alerts, DCF, network telemetry,
  `--universe` subsets and `--resume`.
- Ticker preflight validation with clear unknown-ticker errors (exit 2) in
  every `analyze-*` command.
- Weekly Greenblatt Magic Formula rankings
  (`scripts/compute_greenblatt_rankings.py`, idempotent per day).
- IFRS revenue and cost-of-sales mapping for 20-F/40-F filers.
- Data coherence audit (SEC EDGAR / Yahoo) and unmapped-coverage analysis in
  `docs/`.

### Changed

- Prices are never persisted; always fetched in real time from Yahoo through
  `PriceService` (in-memory cache only).
- Financial guard applied consistently across all book methodologies.
- `historical-valuation` uses a single cached full-history price fetch per
  ticker (37 s → 16 s on the reference case).

### Fixed

- Ford no longer classified as financial by the balance-sheet fingerprint
  (sector keywords take priority).
- Preferred dividend contamination in the DDM for banks.
- CompanyRepository import missing in `app/cli.py`.
- `--no-refresh` now wired through all `analyze-*` commands.
- Leftover `DEBUG` prints removed from the CLI entry points.
- IFRS filers without US-GAAP revenue tags now reconstruct revenue.

### Known limitations

- Fisher's full 15 points require scuttlebutt (not implementable from
  filings); only the quantitative subset is scored.
- Greenblatt rankings require running `compute_greenblatt_rankings.py`
  periodically (weekly recommended); missing or > 30-day-old files read
  INSUFFICIENT_DATA.
- KO does not report R&D in XBRL; Fisher rule 1 returns INSUFFICIENT_DATA.
- ~17% of the analyzable universe (1,061 of 6,064 non-OTC companies) has no
  mapped revenue, almost all structurally revenue-less funds, trusts, SPACs
  and shells — see `docs/unmapped_coverage.md`.
- Financial companies abstain from the Greenblatt Magic Formula and the
  industrial ROC denominator.
