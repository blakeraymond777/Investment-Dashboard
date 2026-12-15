from pathlib import Path

# ============================================================
# GLOBAL CONFIGURATION
# ============================================================

# ------------------------------------------------------------
# Local File Paths (Absolute)
# ------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent

SCRAPED_COMPANY_DATA_CSV = BASE_DIR / "scraped_companies.csv"
SCRAPED_FUND_DATA_CSV = BASE_DIR / "scraped_funds.csv"
DATABASE_PATH = BASE_DIR / "finance_data.db"

# ------------------------------------------------------------
# External API Endpoints
# ------------------------------------------------------------
FUND_TICKERS_URL = "https://www.sec.gov/files/company_tickers_mf.json"
COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SUBMISSIONS_FILE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{acc}.txt"

# ============================================================
# FINANCIAL VARIABLES
# ============================================================
ASSET_CATEGORIES = {
    "EC": "Equity - common", 
    "EP": "Equity - preferred", 
    "DBT": "Debt",
    "STIV": "Short-term investment vehicle", 
    "RA": "Repurchase agreement",
    "LON": "Loan", 
    "SN": "Structured note",
    "ABS-MBS": "Asset-backed - mortgage", 
    "ABS-APCP": "Asset-backed - commercial paper",
    "ABS-CBDO": "Asset-backed - collateralized debt (CLO)", 
    "ABS-O": "Asset-backed - other",
}

UNITS = {
    "NS": "Number of shares", 
    "PA": "Principal amount",
    "NC": "Number of contracts", 
    "OU": "Other units",
}

# ============================================================
# BUSINESS LOGIC VARIABLES
# ============================================================

DB_STALE_DAYS = 7

COMPANIES_TO_SEARCH_KEYS = [
    "Amazon.com Inc",
    "Another NA Company",
    "Netflix Inc",
    "NA-Company!"
]
COMPANIES_TO_SEARCH = FUNDS = {}

USER_ID = 1

START_TIME = END_TIME = None


# ============================================================
# TEST DATA
# ============================================================

# Hard-coded dummy data representing portfolios.
# Format: [ fund ticker, number of shares, user ID ]
MOCK_PORTFOLIOS = [
    ["AAA", 15, 1],
    ["VFIAX", 1000, 1],
    ["FXAIX", 1000, 1],
    ["TEST2_ordering", 10, 1],
    ["VFIAX", 1000, 1],
    ["TEST", 1000000, 1],
    ["ACRNX", 10, 1]
]
