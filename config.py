from pathlib import Path

### Global variables ###
SCRAPED_COMPANY_DATA_CSV = Path("scraped_companies.csv")
SCRAPED_FUND_DATA_CSV = Path("scraped_funds.csv")
DATABASE_PATH = Path("finance_data.db")

# NPORT-P = public monthly-portfolio filing, NPORT-P/A = its amendment
NPORT_FORMS = ("NPORT-P", "NPORT-P/A")

FUND_TICKERS_URL = "https://www.sec.gov/files/company_tickers_mf.json"
COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SUBMISSIONS_FILE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{acc}.txt"

# Default company list to test with
COMPANIES_TO_SEARCH_KEYS = ["Amazon.com Inc", "Another NA Company", "Netflix Inc", "NA-Company!"]
COMPANIES_TO_SEARCH = {}

USER = 1
START_TIME = END_TIME = None
# FUNDS should be a dictionary with the fund ticker, the whole nport document, and the last updated timestamp
FUNDS = {}

DB_STALE_DAYS = 7

# hard coded dummy data representing portfolios
# [ fund ticker, number of shares, user ]
MOCK_PORTFOLIOS = [
    ["AAA", 15, 1],
    ["VFIAX", 1000, 1], 
    ["FXAIX", 1000, 1], 
    ["TEST2_ordering", 10, 1],
    ["VFIAX", 1000, 1], 
    ["TEST", 1000000, 1],
    ["ACRNX", 10, 1]
]


### Global helper functions ###
