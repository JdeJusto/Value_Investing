-- Minimal seed for Financial-DataBase integration tests.
-- Run AFTER all FDB migrations (0001..0026) have been applied.
-- Provides just enough data for tests/integration to pass:
--   * test_fdb_pit.py          (AAPL FY2018 revenue, PIT reads, sp500_constituents)
--   * test_methodology_graham_fdb.py  (AAPL shares_outstanding)
--
-- UUIDs are fixed so foreign keys resolve deterministically.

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

-- 2. Companies: Apple, Twitter, plus 498 generic fillers so the S&P 500
--    universe size check (450 <= n <= 520) passes.
INSERT INTO companies (id, legal_name, sector, industry, currency, is_active)
VALUES
    ('22222222-2222-2222-2222-222222222222', 'Apple Inc.', 'Technology', 'Consumer Electronics', 'USD', TRUE),
    ('33333333-3333-3333-3333-333333333333', 'Twitter Inc.', 'Communication Services', 'Interactive Media', 'USD', TRUE)
;

INSERT INTO companies (id, legal_name, sector, industry, currency, is_active)
SELECT
    gen_random_uuid(),
    'Generic Co ' || i,
    'Technology',
    'Software',
    'USD',
    TRUE
FROM generate_series(1, 498) AS i;

-- 3. Company identifiers (CIK + ticker) for every company, provider = SEC EDGAR.
INSERT INTO company_identifiers (company_id, identifier_type, identifier_value, provider_id, is_primary)
SELECT c.id, 'CIK',
    CASE c.id
        WHEN '22222222-2222-2222-2222-222222222222' THEN '0000320193'
        WHEN '33333333-3333-3333-3333-333333333333' THEN '0000789019'
        ELSE lpad(1000000000 + row_number() OVER ()::int, 10, '0')
    END,
    dp.id,
    TRUE
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp;

INSERT INTO company_identifiers (company_id, identifier_type, identifier_value, provider_id, is_primary)
SELECT c.id, 'TICKER',
    CASE c.id
        WHEN '22222222-2222-2222-2222-222222222222' THEN 'AAPL'
        WHEN '33333333-3333-3333-3333-333333333333' THEN 'TWTR'
        ELSE 'GEN' || lpad(row_number() OVER ()::int, 4, '0')
    END,
    dp.id,
    TRUE
FROM companies c
CROSS JOIN LATERAL (SELECT id FROM data_providers WHERE name = 'SEC EDGAR') dp;

-- 4. FX currencies / rates (USD = base, rate 1.0 so no conversion needed).
INSERT INTO fx_currencies (code, name) VALUES ('USD', 'US dollar')
ON CONFLICT (code) DO NOTHING;

INSERT INTO fx_rates (currency, rate_date, usd_per_unit, source)
VALUES ('USD', '2018-09-29', 1.0, 'test'), ('USD', '2017-09-30', 1.0, 'test')
ON CONFLICT (currency, rate_date) DO NOTHING;

-- 5. Financial facts for Apple (the assertions in tests/integration).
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

-- FY2017 revenue (so list_years_pit with as_of=2018-01-01 has a prior year).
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

-- Apple shares outstanding (>1B so the Graham integration test passes).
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
    ('TWTR', DATE '2013-12-01', DATE '2022-10-27', '33333333-3333-3333-3333-333333333333', 'test')
;

INSERT INTO sp500_constituents (ticker, start_date, end_date, company_id, source)
SELECT
    'GEN' || lpad(i::text, 4, '0'),
    DATE '2010-01-01',
    NULL,
    c.id,
    'test'
FROM companies c
CROSS JOIN LATERAL (SELECT row_number() OVER () AS i FROM generate_series(1, 498) gs) gs
WHERE c.id NOT IN ('22222222-2222-2222-2222-222222222222', '33333333-3333-3333-3333-333333333333')
LIMIT 498;

-- 7. Refresh the core_financials materialized view so get_core_financials /
--    get_best_available see the seeded facts.
REFRESH MATERIALIZED VIEW core_financials;
