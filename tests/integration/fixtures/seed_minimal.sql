-- Minimal seed for Financial-DataBase integration tests.
-- Run AFTER all FDB migrations (0001..0026) have been applied.
-- Provides just enough data for tests/integration to pass:
--   * test_fdb_pit.py                 (AAPL FY2018 revenue, PIT reads, sp500)
--   * test_methodology_graham_fdb.py  (AAPL shares_outstanding)
--
-- UUIDs are fixed for the two named companies so foreign keys resolve
-- deterministically; filler companies are generated in one statement.

-- 1. SEC EDGAR provider (fixed UUID so company_identifiers can reference it)
INSERT INTO data_providers (id, name, type, display_name, base_url, rate_limit_per_second, is_active)
VALUES (
    '11111111-1111-1111-1111-111111111111',
    'SEC EDGAR',
    'sec',
    'SEC EDGAR',
    'https://www.sec.gov',
    10.0,
    TRUE
)
ON CONFLICT (name) DO NOTHING;

-- 2. Companies: Apple and Twitter (fixed ids), plus 498 fillers so the
--    S&P 500 universe size check (450 <= n <= 520) passes.
INSERT INTO companies (id, legal_name, sector, industry, currency, is_active)
VALUES
    ('22222222-2222-2222-2222-222222222222', 'Apple Inc.', 'Technology', 'Consumer Electronics', 'USD', TRUE),
    ('33333333-3333-3333-3333-333333333333', 'Twitter Inc.', 'Communication Services', 'Interactive Media', 'USD', TRUE);

INSERT INTO companies (id, legal_name, sector, industry, currency, is_active)
SELECT gen_random_uuid(), 'Generic Co ' || i, 'Technology', 'Software', 'USD', TRUE
FROM generate_series(1, 498) AS i;

-- 3. Identifiers (CIK + TICKER), provider = SEC EDGAR.
--    Named companies get real identifiers; fillers derive a stable ticker
--    from their legal-name index so every later join is deterministic.
INSERT INTO company_identifiers (company_id, identifier_type, identifier_value, provider_id, is_primary)
SELECT
    c.id,
    'CIK',
    CASE c.legal_name
        WHEN 'Apple Inc.' THEN '0000320193'
        WHEN 'Twitter Inc.' THEN '0000789019'
        ELSE lpad((1000000000 + substring(c.legal_name from '[0-9]+$')::int)::text, 10, '0')
    END,
    dp.id,
    TRUE
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp;

INSERT INTO company_identifiers (company_id, identifier_type, identifier_value, provider_id, is_primary)
SELECT
    c.id,
    'TICKER',
    CASE c.legal_name
        WHEN 'Apple Inc.' THEN 'AAPL'
        WHEN 'Twitter Inc.' THEN 'TWTR'
        ELSE 'GEN' || lpad(substring(c.legal_name from '[0-9]+$'), 4, '0')
    END,
    dp.id,
    TRUE
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp;

-- 4. FX currencies / rates (USD base, rate 1.0 so no conversion is applied).
INSERT INTO fx_currencies (code, name) VALUES ('USD', 'US dollar')
ON CONFLICT (code) DO NOTHING;

INSERT INTO fx_rates (currency, rate_date, usd_per_unit, source)
VALUES ('USD', '2018-09-29', 1.0, 'test'), ('USD', '2017-09-30', 1.0, 'test')
ON CONFLICT (currency, rate_date) DO NOTHING;

-- 5. Apple facts exercising the integration assertions.
--    FY2018 revenue $265.595B (Apple FY2018 10-K, filed 2018-11-05).
INSERT INTO financial_facts (
    company_id, filing_id, provider_id, concept, value, unit,
    period_start, period_end, fiscal_year, fiscal_period, form,
    source_id, filing_date, namespace
)
SELECT
    c.id, NULL, dp.id,
    'Revenues', 265595000000.0, 'USD',
    DATE '2017-09-30', DATE '2018-09-29', 2018, 'FY', '10-K',
    'test-apple-2018-revenue', DATE '2018-11-05', 'us-gaap'
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp
WHERE c.id = '22222222-2222-2222-2222-222222222222';

-- FY2017 revenue so list_years_pit(as_of=2018-01-01) has a prior year.
INSERT INTO financial_facts (
    company_id, filing_id, provider_id, concept, value, unit,
    period_start, period_end, fiscal_year, fiscal_period, form,
    source_id, filing_date, namespace
)
SELECT
    c.id, NULL, dp.id,
    'Revenues', 229234000000.0, 'USD',
    DATE '2016-09-24', DATE '2017-09-30', 2017, 'FY', '10-K',
    'test-apple-2017-revenue', DATE '2017-11-03', 'us-gaap'
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp
WHERE c.id = '22222222-2222-2222-2222-222222222222';

-- Apple FY2018 balance sheet (10-K): assets/liabilities/equity so the PIT
-- core read has a non-null liabilities_effective.
INSERT INTO financial_facts (
    company_id, filing_id, provider_id, concept, value, unit,
    period_start, period_end, fiscal_year, fiscal_period, form,
    source_id, filing_date, namespace
)
SELECT
    c.id, NULL, dp.id,
    f.concept, f.value, 'USD',
    NULL, DATE '2018-09-29', 2018, 'FY', '10-K',
    'test-apple-2018-' || lower(f.concept), DATE '2018-11-05', 'us-gaap'
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp
CROSS JOIN (VALUES
    ('Assets', 365725000000.0),
    ('Liabilities', 258578000000.0),
    ('StockholdersEquity', 107147000000.0)
) AS f(concept, value)
WHERE c.id = '22222222-2222-2222-2222-222222222222';

-- Apple shares outstanding (> 1B so the Graham integration test passes).
INSERT INTO financial_facts (
    company_id, filing_id, provider_id, concept, value, unit,
    period_start, period_end, fiscal_year, fiscal_period, form,
    source_id, filing_date, namespace
)
SELECT
    c.id, NULL, dp.id,
    'CommonStockSharesOutstanding', 5000000000.0, 'shares',
    DATE '2018-09-29', DATE '2018-09-29', 2018, 'FY', '10-K',
    'test-apple-2018-shares', DATE '2018-11-05', 'us-gaap'
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp
WHERE c.id = '22222222-2222-2222-2222-222222222222';

-- 6. Historical S&P 500 membership (half-open intervals).
INSERT INTO sp500_constituents (ticker, start_date, end_date, company_id, source)
VALUES
    ('AAPL', DATE '2015-01-01', NULL, '22222222-2222-2222-2222-222222222222', 'test'),
    ('TWTR', DATE '2013-12-01', DATE '2022-10-27', '33333333-3333-3333-3333-333333333333', 'test');

INSERT INTO sp500_constituents (ticker, start_date, end_date, company_id, source)
SELECT
    'GEN' || lpad(substring(c.legal_name from '[0-9]+$'), 4, '0'),
    DATE '2010-01-01',
    NULL,
    c.id,
    'test'
FROM companies c
WHERE c.legal_name LIKE 'Generic Co %';

-- 7. Refresh the core view so get_core_financials/get_best_available see it.
REFRESH MATERIALIZED VIEW core_financials;
