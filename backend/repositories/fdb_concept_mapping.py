"""XBRL concept mappings for Financial-DataBase facts.

Pure move out of ``financial_database_repository``: the curated concept to
field maps, the priority rankings, and the net-income convention helper. The
repository imports these names and re-exports them, so every existing import
path keeps working.
"""

from __future__ import annotations

# XBRL concepts carrying a stock-split conversion ratio (shares-after /
# shares-before per split, unit 'pure', period_end = effective split date).
# Used to reconstruct ``split_adjustment_factor`` on NormalizedFinancials so
# the methodologies stay hermetic (the factor is data, not a price lookup).
_SPLIT_RATIO_CONCEPTS = (
    "StockholdersEquityNoteStockSplitConversionRatio",
    "StockholdersEquityNoteStockSplitConversionRatio1",
)


#: Bank/insurance gross-interest-revenue tags. The normalizer nets them with
#: interest expense to reconstruct a bank's net-interest component, mirroring
#: the InterestIncomeExpenseNet path for filers that only report the gross tag.
BANK_INTEREST_INCOME_CONCEPTS = (
    "InterestIncomeOperating",
    "InterestAndDividendIncomeOperating",
)


# Concept mapping from Financial-DataBase XBRL concepts to Value Investing fields
# This maps common XBRL concepts to the financial statement fields we use
INCOME_STATEMENT_CONCEPTS = {
    # Revenue
    "Revenues": "revenue",
    "Revenue": "revenue",
    "RegulatedAndUnregulatedOperatingRevenue": "revenue",
    "SalesRevenueNet": "revenue",
    "RevenueFromContractWithCustomerExcludingAssessedTax": "revenue",
    "RevenueFromContractWithCustomerIncludingAssessedTax": "revenue",
    # IFRS 15 tag used by 20-F/40-F filers (e.g. SOPHiA GENETICS); stored by
    # Financial-DataBase under the IFRS concept name.
    "RevenueFromContractsWithCustomers": "revenue",
    # IFRS filers that split the top line into goods and other revenue
    # (Sanofi: RevenueFromSaleOfGoods + OtherRevenue). The normalizer sums the
    # components only when no total revenue concept was filed.
    "RevenueFromSaleOfGoods": "revenue",
    "OtherRevenue": "revenue",
    # Bank top line: total revenues net of interest expense.
    "RevenuesNetOfInterestExpense": "revenue",
    "SalesRevenueGoodsNet": "revenue",
    "SalesRevenueServicesNet": "revenue",
    # REITs file their rental income here when no 'Revenues' tag is present
    "OperatingLeaseLeaseIncome": "revenue",
    # Alternative real-estate rental revenue tags (no 'Revenues' tag filed)
    "OperatingLeaseIncome": "revenue",
    "RentalRevenue": "revenue",
    "RealEstateRevenueNet": "revenue",
    # Cost of Goods Sold
    "CostOfGoodsSold": "cogs",
    "CostOfRevenue": "cogs",
    "CostOfGoodsAndServicesSold": "cogs",
    # IFRS cost line used by 20-F/40-F filers.
    "CostOfSales": "cogs",
    # Gross Profit
    "GrossProfit": "gross_profit",
    # Operating Expenses
    "OperatingExpenses": "operating_expense",
    # REITs file their total operating costs and expenses (rental property
    # costs + D&A + G&A) here when no 'OperatingExpenses' tag is present.
    "CostsAndExpenses": "operating_expense",
    "ResearchAndDevelopmentExpense": "research_development",
    # JNJ files essentially all R&D under the ExcludingAcquiredInProcessCost
    # tag; its plain tag only carries a residual. The dominance override in
    # _normalize_financial_facts keeps the more complete figure.
    "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost": "research_development",
    "SellingGeneralAndAdministrativeExpense": "sga",
    # Fallback for filers that only break out G&A (no combined SG&A tag).
    "GeneralAndAdministrativeExpense": "sga",
    # Operating Income
    "OperatingIncomeLoss": "operating_income",
    "OperatingIncome": "operating_income",
    # IFRS operating profit (20-F/40-F filers; TotalEnergies/Sanofi).
    "ProfitLossFromOperatingActivities": "operating_income",
    # EBIT (rarely reported separately; filers of OperatingIncomeLoss get a
    # matching ebit via the fallback in _normalize_financial_facts)
    "EBIT": "ebit",
    # EBITDA
    "EBITDA": "ebitda",
    # Non-operating Income/Expense
    "NonoperatingIncomeExpense": "non_operating_income_expense",
    # Fallback for filers that only tag the "other nonoperating" line.
    "OtherNonoperatingIncomeExpense": "non_operating_income_expense",
    # Interest Expense
    "InterestExpense": "interest_expense",
    "InterestExpenseNonoperating": "interest_expense",
    # IFRS finance costs (interest + other financing charges). Ranked last so
    # a dedicated interest tag still wins; used to rebuild EBIT for 20-F/40-F
    # filers that do not file an operating-profit line (TotalEnergies FY2025).
    "FinanceCosts": "interest_expense",
    # Tax Provision
    "IncomeTaxExpenseBenefit": "tax_provision",
    "IncomeTaxExpense": "tax_provision",
    # IFRS continuing-operations tax line (TotalEnergies, AstraZeneca).
    "IncomeTaxExpenseContinuingOperations": "tax_provision",
    # Pretax Income
    "IncomeLossBeforeIncomeTaxes": "pretax_income",
    "PretaxIncome": "pretax_income",
    # IFRS profit before tax (20-F/40-F filers). TotalEnergies files it as
    # AccountingProfit, AstraZeneca as ProfitLossBeforeTax; both are used to
    # rebuild EBIT when no operating-profit tag is filed.
    "AccountingProfit": "pretax_income",
    "ProfitLossBeforeTax": "pretax_income",
    # The standard US-GAAP pretax line for most filers (COLD, AAPL, ...)
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest": "pretax_income",
    # Pretax variant used by filers with equity-method/minority interests.
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments": "pretax_income",
    # Net Income
    "NetIncomeLossAvailableToCommonStockholdersBasic": "net_income",
    "NetIncomeLossAvailableToCommonStockholdersDiluted": "net_income",
    "NetIncomeLoss": "net_income",
    "NetIncome": "net_income",
    "ProfitLoss": "net_income",
    # Last-resort fallback for filers that tag continuing operations only.
    "IncomeLossFromContinuingOperations": "net_income",
    # Preferred dividends (income statement). The DDM subtracts them from the
    # total dividend base for financials whose only cash tag is the total
    # PaymentsOfDividends (JPM, C, GS, MS...); common-only tags are preferred
    # where they exist.
    "DividendsPreferredStock": "preferred_dividends",
    "DividendsPreferredStockCash": "preferred_dividends",
    "PreferredStockDividendsAndOtherAdjustments": "preferred_dividends",
}

# Some companies tag several elements with identical fiscal periods (e.g.
# RevenueFromContractWithCustomerExcludingAssessedTax for a single quarter vs
# Revenues for the full year, both with period_end=Dec-31). When several
# concepts map to the same field, prefer the most complete/representative one.
INCOME_FIELD_PRIORITY = {
    "revenue": [
        "Revenues",
        "Revenue",
        "RegulatedAndUnregulatedOperatingRevenue",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "SalesRevenueServicesNet",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        # IFRS 15 revenue (20-F/40-F filers); after the US-GAAP tags so a
        # filer reporting both prefers the domestic tag.
        "RevenueFromContractsWithCustomers",
        # Bank top line (net interest + noninterest); only some banks file it.
        "RevenuesNetOfInterestExpense",
        # REIT rental income; ranked last so explicit revenue tags win, with a
        # value-based override in _normalize_financial_facts for REITs whose
        # rental income is the whole top line (e.g. CPT).
        "OperatingLeaseLeaseIncome",
        "OperatingLeaseIncome",
        "RentalRevenue",
        "RealEstateRevenueNet",
        # IFRS split components: only used when no total revenue was filed;
        # the normalizer sums them (Sanofi files goods + other revenue).
        "RevenueFromSaleOfGoods",
        "OtherRevenue",
    ],
    "operating_income": [
        "OperatingIncomeLoss",
        "OperatingIncome",
        "ProfitLossFromOperatingActivities",
    ],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossBeforeIncomeTaxes",
        "PretaxIncome",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        # IFRS profit before tax (20-F/40-F filers); after the US-GAAP tags.
        "AccountingProfit",
        "ProfitLossBeforeTax",
    ],
    "sga": [
        "SellingGeneralAndAdministrativeExpense",
        "GeneralAndAdministrativeExpense",
    ],
    "non_operating_income_expense": [
        "NonoperatingIncomeExpense",
        "OtherNonoperatingIncomeExpense",
    ],
    "interest_expense": [
        # The plain tag is consistently the expense line; Nonoperating is the
        # REIT/common alternative used when the plain tag is absent (COLD).
        "InterestExpense",
        "InterestExpenseNonoperating",
        # IFRS finance costs; only chosen when no dedicated interest tag exists.
        "FinanceCosts",
    ],
    "operating_expense": [
        # OperatingExpenses is the intended total where filed; CostsAndExpenses
        # is the REIT-style total operating costs line and only fills the gap.
        "OperatingExpenses",
        "CostsAndExpenses",
    ],
    "net_income": [
        "NetIncomeLossAvailableToCommonStockholdersBasic",
        "NetIncomeLossAvailableToCommonStockholdersDiluted",
        "NetIncomeLoss",
        "NetIncome",
        "ProfitLoss",
        "IncomeLossFromContinuingOperations",
    ],
}
INCOME_CONCEPT_RANK = {
    concept: rank
    for field, concepts in INCOME_FIELD_PRIORITY.items()
    for rank, concept in enumerate(concepts)
}

#: Net-income concepts and the convention they represent. "Available to
#: common" subtracts preferred dividends, so per-share metrics (EPS, P/E,
#: DDM) use it while the consolidated figure is the whole-company number.
_AVAILABLE_TO_COMMON_NET_INCOME = (
    "NetIncomeLossAvailableToCommonStockholdersBasic",
    "NetIncomeLossAvailableToCommonStockholdersDiluted",
)
_CONSOLIDATED_NET_INCOME = ("NetIncomeLoss", "NetIncome", "ProfitLoss")


def _income_convention(concept: str | None) -> str | None:
    """Label the net-income convention from the winning XBRL concept."""
    if concept in _AVAILABLE_TO_COMMON_NET_INCOME:
        return "available_to_common"
    if concept in _CONSOLIDATED_NET_INCOME:
        return "consolidated"
    return None


# Some companies file several capital-expenditure elements for the same period
# (e.g. AEP reports both PaymentsToAcquireProductiveAssets and the broader
# SegmentExpenditureAdditionToLongLivedAssets). Rank the concepts so the most
# complete figure wins instead of an arbitrary first-match.
CASH_FLOW_FIELD_PRIORITY = {
    "operating_cash_flow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "OperatingCashFlow",
        # IFRS 20-F/40-F filers (AZN, BTI, SAP, SNY, TM, TSM).
        "CashFlowsFromUsedInOperatingActivities",
        # Filers with discontinued operations (e.g. JCI after divesting its
        # residential HVAC business) tag OCF only under the continuing-
        # operations variant; the plain tag is preferred when both exist.
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "capital_expenditure": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "SegmentExpenditureAdditionToLongLivedAssets",
        "PaymentsToAcquireProductiveAssets",
        # 20-F/40-F IFRS filers (AZN, BTI, TSM and the combined intangible
        # variant used by BTI/SAP/SNY).
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets",
        # Older Alibaba filings (US-GAAP 20-F) tag capex here.
        "PaymentsToAcquireOtherPropertyPlantAndEquipment",
        # Verizon tags its network capex only under this variant.
        "PaymentsToAcquireOtherProductiveAssets",
        "PaymentsForConstructionInProcess",
        "CapitalExpenditures",
        "CapitalExpenditure",
    ],
    "depreciation_amortization": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        # Variant add-back tags used by utilities (AEE: ...AccretionNet) and
        # capital-intensive filers (PWR: Depreciation).
        "DepreciationAmortizationAndAccretionNet",
        "Depreciation",
        # Single-line-item (non-add-back) tags ranked last; only chosen when no
        # complete add-back tag exists.
        "UtilitiesOperatingExpenseDepreciationAndAmortization",
        "CostOfGoodsSoldDepreciationDepletionAndAmortization",
    ],
    "dividends_paid": [
        # Common-stock-specific tags first: USB/WFC file
        # PaymentsOfDividendsCommonStock, BAC files DividendsCommonStockCash;
        # the broader total-dividend tags (JPM's PaymentsOfDividends, the
        # ordinary-dividend variant) are fallbacks.
        "PaymentsOfDividendsCommonStock",
        "DividendsCommonStockCash",
        "PaymentsOfDividends",
        "PaymentsOfOrdinaryDividends",
        # IFRS cash-flow tag used by TD Bank and other 40-F filers.
        "DividendsPaidClassifiedAsFinancingActivities",
        "DividendsPaid",
    ],
    "repurchase_of_stock": [
        "PaymentsForRepurchaseOfEquity",
        "RepurchaseOfCommonStock",
        # Fallbacks for filers that only tag the repurchase at cost.
        "PaymentsForRepurchaseOfCommonStock",
        "StockRepurchasedDuringPeriodValue",
    ],
}
CASH_FLOW_CONCEPT_RANK = {
    concept: rank
    for field, concepts in CASH_FLOW_FIELD_PRIORITY.items()
    for rank, concept in enumerate(concepts)
}

# Several balance-sheet concepts can map to the same field. For net PPE the
# specificity differs: a generic net PP&E tag is the cleanest figure, the
# ROU-inclusive variant is a proxy, and oil-and-gas capitalized costs are the
# right net fixed assets for an E&P whose generic PP&E line is only surface
# assets. Lower rank wins.
BALANCE_FIELD_PRIORITY = {
    "net_ppe": [
        "PropertyPlantAndEquipmentNet",
        "PropertyPlantAndEquipment",
        "PropertyPlantAndEquipmentIncludingRightofuseAssets",
        "CapitalizedCostsOilAndGasProducingActivitiesNet",
        "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
    ],
}
BALANCE_CONCEPT_RANK = {
    concept: rank
    for field, concepts in BALANCE_FIELD_PRIORITY.items()
    for rank, concept in enumerate(concepts)
}

# Total debt = current + non-current portion, each taken from the newest
# balance comparative. Companies file several interchangeable tags for the
# same portion (LongTermDebt / DebtNoncurrent / LongTermDebtNoncurrent for
# non-current; DebtCurrent / ShortTermBorrowings / CommercialPaper for
# current), so ONE concept per portion is preferred by priority: summing
# every distinct tag would double count aliases (e.g. Newmont reports
# LongTermDebt and LongTermDebtNoncurrent with the same value, and D reports
# LongTermDebt plus the overlapping LongTermDebtAndCapitalLeaseObligations).
DEBT_CURRENT_PRIORITY = [
    "DebtCurrent",
    "ShortTermBorrowings",
    "CommercialPaper",
    # IFRS current borrowings (20-F/40-F filers: Sanofi, AstraZeneca, BTI).
    "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",
    "ShorttermBorrowings",
    "LongTermDebtAndCapitalLeaseObligationsCurrent",
    # Current portion of long-term debt; last so a broader current-debt tag wins.
    "LongTermDebtCurrent",
]
# This XBRL concept is an aggregate that already includes current maturities.
# It must not be added to the separate non-current tag for the same debt.
DEBT_TOTAL_PRIORITY = [
    "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
]
DEBT_NONCURRENT_PRIORITY = [
    "LongTermDebtAndCapitalLeaseObligations",
    "LongTermDebt",
    "DebtNoncurrent",
    "LongTermDebtNoncurrent",
    # Convertible notes are long-term debt for 20-F filers (BABA FY2024-26).
    "ConvertibleDebtNoncurrent",
    # IFRS non-current borrowings (20-F/40-F filers: Sanofi, AstraZeneca, BTI).
    "LongtermBorrowings",
    "LongTermNotesPayable",
    "SeniorNotes",
    # REITs (COLD, ...) tag their mortgage/notes debt here when no broader
    # long-term-debt tag exists; ranked last so a real total always wins.
    "SecuredDebt",
]
DEBT_CURRENT_RANK = {
    concept: rank for rank, concept in enumerate(DEBT_CURRENT_PRIORITY)
}
DEBT_NONCURRENT_RANK = {
    concept: rank for rank, concept in enumerate(DEBT_NONCURRENT_PRIORITY)
}
DEBT_TOTAL_RANK = {concept: rank for rank, concept in enumerate(DEBT_TOTAL_PRIORITY)}

BALANCE_SHEET_CONCEPTS = {
    # Total Assets
    "Assets": "total_assets",
    "AssetsTotal": "total_assets",
    # Accounting identity fallback (liabilities + equity = assets).
    "LiabilitiesAndStockholdersEquity": "total_assets",
    # Current Assets
    "AssetsCurrent": "current_assets",
    # IFRS current assets (20-F/40-F filers: Sanofi, AstraZeneca, BTI, RACE).
    "CurrentAssets": "current_assets",
    "CashAndCashEquivalentsAtCarryingValue": "cash_and_equivalents",
    "CashAndCashEquivalents": "cash_and_equivalents",
    "AccountsReceivableNetCurrent": "accounts_receivable",
    # Unclassified balance sheets (banks, REITs) use the non-current variant.
    "AccountsReceivableNet": "accounts_receivable",
    "InventoryNet": "inventory",
    # Total Liabilities
    "Liabilities": "total_liabilities",
    "LiabilitiesTotal": "total_liabilities",
    # Current Liabilities
    "LiabilitiesCurrent": "current_liabilities",
    # IFRS current liabilities (20-F/40-F filers: Sanofi, AstraZeneca, BTI).
    "CurrentLiabilities": "current_liabilities",
    "AccountsPayableCurrent": "accounts_payable",
    # Combined payable+accrued line used by unclassified balance sheets.
    "AccountsPayableAndAccruedLiabilitiesCurrent": "accounts_payable",
    # Long Term Liabilities
    "LongTermLiabilities": "long_term_liabilities",
    # Total Debt (approximation)
    "DebtCurrent": "total_debt",
    "DebtNoncurrent": "total_debt",
    "LongTermDebt": "total_debt",
    "LongTermDebtNoncurrent": "total_debt",
    # Cash and Equivalents
    "CashAndCashEquivalentsAtCarryingValue": "cash_and_equivalents",  # noqa: F601 — XBRL alias of the pair above
    "CashAndCashEquivalents": "cash_and_equivalents",  # noqa: F601 — XBRL alias of the pair above
    # Asset managers/others that report only the restricted-inclusive total
    # (e.g. BEN: CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents)
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents": "cash_and_equivalents",
    # Net property, plant and equipment (Greenblatt's ROC denominator)
    "PropertyPlantAndEquipmentNet": "net_ppe",
    # IFRS net PP&E carrying amount (20-F/40-F filers: Sanofi, AstraZeneca).
    "PropertyPlantAndEquipment": "net_ppe",
    # IFRS PP&E including right-of-use assets (TotalEnergies FY2025 files
    # only this variant, no plain PP&E tag).
    "PropertyPlantAndEquipmentIncludingRightofuseAssets": "net_ppe",
    # E&P filers tag net oil-and-gas properties here; the generic PP&E tags
    # cover only surface/office assets (APA reports 146M there vs 12.5B of
    # producing properties). Ranked after the generic net tags below.
    "CapitalizedCostsOilAndGasProducingActivitiesNet": "net_ppe",
    # US filers that combine PP&E with finance-lease ROU assets (AT&T, AMT,
    # APA): the "AfterAccumulatedDepreciation..." tag is the net carrying
    # amount; the "Before..." sibling is gross.
    "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization": "net_ppe",
    # Gross - accumulated depreciation identity, used only when no net tag is
    # filed (derived in _calculate_derived_fields).
    "PropertyPlantAndEquipmentGross": "ppe_gross",
    "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetBeforeAccumulatedDepreciationAndAmortization": "ppe_gross",
    "AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment": "ppe_accumulated_depreciation",
    # Working Capital (calculated as Current Assets - Current Liabilities)
    # We'll calculate this separately since it's not typically stored directly
    # Retained Earnings
    "RetainedEarningsAccumulatedDeficit": "retained_earnings",
    "RetainedEarnings": "retained_earnings",
    # Stockholders Equity
    "StockholdersEquity": "stockholders_equity",
    "TotalEquityGrossMinorityInterest": "stockholders_equity",
    "ShareholdersEquity": "stockholders_equity",
    # IFRS total equity (20-F/40-F filers; Sanofi/TotalEnergies). Last so a
    # US-GAAP total filed alongside it wins.
    "Equity": "stockholders_equity",
    # Shares Outstanding
    "WeightedAverageNumberOfSharesOutstandingBasic": "shares_outstanding",
    "WeightedAverageNumberOfSharesOutstanding": "shares_outstanding",
    "WeightedAverageNumberOfSharesOutstandingDiluted": "shares_outstanding",
    # Most filers tag the diluted average with this word order (5,489 companies).
    "WeightedAverageNumberOfDilutedSharesOutstanding": "shares_outstanding",
    # Combined basic+diluted tag; last-resort fallback.
    "WeightedAverageNumberOfShareOutstandingBasicAndDiluted": "shares_outstanding",
    # Point-in-time share counts (cover page / balance sheet). Financial-DataBase
    # stores these for most filers, and they are the only per-year share count
    # that survives when the weighted-average concepts are absent — without
    # them the P/E and P/BV criteria could never be evaluated.
    "CommonStockSharesOutstanding": "shares_outstanding",
    "EntityCommonStockSharesOutstanding": "shares_outstanding",
}

CASH_FLOW_CONCEPTS = {
    # Operating Cash Flow
    "NetCashProvidedByUsedInOperatingActivities": "operating_cash_flow",
    "OperatingCashFlow": "operating_cash_flow",
    # see CASH_FLOW_FIELD_PRIORITY['operating_cash_flow']
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations": "operating_cash_flow",
    # IFRS 20-F/40-F filers.
    "CashFlowsFromUsedInOperatingActivities": "operating_cash_flow",
    # Capital Expenditure (positive value)
    "PaymentsToAcquireProductiveAssets": "capital_expenditure",
    "PaymentsToAcquireOtherProductiveAssets": "capital_expenditure",
    "PaymentsToAcquirePropertyPlantAndEquipment": "capital_expenditure",
    "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities": "capital_expenditure",
    "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets": "capital_expenditure",
    "PaymentsToAcquireOtherPropertyPlantAndEquipment": "capital_expenditure",
    "SegmentExpenditureAdditionToLongLivedAssets": "capital_expenditure",
    "PaymentsForConstructionInProcess": "capital_expenditure",
    "CapitalExpenditures": "capital_expenditure",
    "CapitalExpenditure": "capital_expenditure",
    # Free Cash Flow (we'll calculate this as Operating CF - CapEx)
    # Depreciation and Amortization
    "DepreciationDepletionAndAmortization": "depreciation_amortization",
    "DepreciationAndAmortization": "depreciation_amortization",
    # Utilities/multi-entity filers use variant tags for the D&A add-back
    "DepreciationAmortizationAndAccretionNet": "depreciation_amortization",
    "Depreciation": "depreciation_amortization",
    "UtilitiesOperatingExpenseDepreciationAndAmortization": "depreciation_amortization",
    "CostOfGoodsSoldDepreciationDepletionAndAmortization": "depreciation_amortization",
    # Dividends Paid
    "PaymentsOfDividendsCommonStock": "dividends_paid",
    "DividendsCommonStockCash": "dividends_paid",
    "PaymentsOfDividends": "dividends_paid",
    "PaymentsOfOrdinaryDividends": "dividends_paid",
    "DividendsPaidClassifiedAsFinancingActivities": "dividends_paid",
    "DividendsPaid": "dividends_paid",
    # Repurchase of Stock
    "PaymentsForRepurchaseOfEquity": "repurchase_of_stock",
    "RepurchaseOfCommonStock": "repurchase_of_stock",
    # Fallbacks for filers that only tag the repurchased value at cost.
    "PaymentsForRepurchaseOfCommonStock": "repurchase_of_stock",
    "StockRepurchasedDuringPeriodValue": "repurchase_of_stock",
    # Working Capital Change (we'll calculate this)
}


CORE_STATEMENT_CONCEPTS = sorted(
    set(INCOME_STATEMENT_CONCEPTS)
    | set(BALANCE_SHEET_CONCEPTS)
    | set(CASH_FLOW_CONCEPTS)
)


#: Cash dividend tags that already exclude preferred dividends; when one of
#: these wins for ``dividends_paid`` the income-statement preferred figure
#: must not be subtracted again by the DDM.
_COMMON_ONLY_DIVIDEND_CONCEPTS = frozenset(
    {"PaymentsOfDividendsCommonStock", "DividendsCommonStockCash"}
)


# --- the inverse map: one canonical concept per normalized field -----------
# Financial-DataBase reconstructs ``NormalizedFinancials`` from raw facts;
# the file-based stores keep only the normalized fields. Readers that expect
# the raw-fact shape (``FinancialsViewService.fetch_facts`` → the insights,
# alerts and scorecard) can rebuild it by re-labelling each field with its
# highest-priority concept. Field priority lists win, then the statement
# tables, so the chosen tag always matches the normalizer's choice.
_FIELD_PRIORITY: dict[str, list[str]] = {
    **INCOME_FIELD_PRIORITY,
    **CASH_FLOW_FIELD_PRIORITY,
}


def _representative_concepts() -> dict[str, str]:
    """One canonical XBRL concept per normalized field (first wins)."""
    concepts: dict[str, str] = {}
    for field, names in _FIELD_PRIORITY.items():
        if names:
            concepts.setdefault(field, names[0])
    for table in (
        BALANCE_SHEET_CONCEPTS,
        INCOME_STATEMENT_CONCEPTS,
        CASH_FLOW_CONCEPTS,
    ):
        for concept, field in table.items():
            concepts.setdefault(field, concept)
    return concepts


#: normalized field -> the XBRL concept used to re-emit it as a fact.
FIELD_CONCEPT: dict[str, str] = _representative_concepts()
