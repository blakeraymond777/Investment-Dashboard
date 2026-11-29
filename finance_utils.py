import re
import db_utils
import data_scraping_utils
import time
from threading import Thread, Lock

# Declare class variables
# static globals
USER = 1
START_TIME = END_TIME = None
# FUNDS should be a dictionary with the fund ticker and the nport
FUNDS = {}

LOCK = Lock()

# TODO make global variables file
COMPANIES_TO_SEARCH_KEYS = ["Amazon.com Inc", "Another NA Company", "Netflix", "NA-Company!"]

# manage program timer
def timer():
    global START_TIME, END_TIME
    if START_TIME is None:
        START_TIME = time.perf_counter()
    else:
        END_TIME = time.perf_counter()
        elapsed_time = END_TIME - START_TIME
        print(f"\nExecution time: {elapsed_time:.4f} seconds\n")
    return

# nicely print results
def print_exposures():
    print("\n\n---------------------------------------")
    print("| Companies with Calculated Exposures |")
    print("---------------------------------------")
    for company, info in COMPANIES_TO_SEARCH.items():
        print(f"{company} --> {"no exposure found" if info["amount"] == 0.0 else f"${info["amount"]:,.2f}"}")
    print("---------------------------------------")
    return

# use fund report filing to determine percentage weights of various company holdings and update cumulative portfolio table
def calculate_company_exposures_for_fund(fund, num_shares):
    # 0            --> no key was found in database
    # None         --> key found in database but no or stale nport_document value
    # Value (else) --> nport_document exists
    nport = FUNDS.get(fund, 0)
    match nport:
        case 0:
            print(f"Fund not found in database: {fund}")
            return
        case None:
            print(f"Fund {fund} has no cached nport document in database. Fetching from SEC...")
            nport = data_scraping_utils.fetch_latest_nport_txt(fund)
            if nport is None:
                print(f"\tCould not find an N-PORT filing for fund: {fund}. It will not be calculated in the results")
                return
            else:
                # update the existing record because we fetched a new document
                print(f"Updating cached nport document for database entry of fund {fund}")
                db_utils.update_existing_fund(fund, nport)
        case _:
            print(f"Using cached nport document for fund {fund}!")

    # Parse all holdings of the fund into iterable sections
    fund_investments = re.findall(r'<invstOrSec>.*?</invstOrSec>', str(nport), re.DOTALL)

    # loop through all fund_positions and check for each of the companies to search
    for fund_position in fund_investments:
        for company in COMPANIES_TO_SEARCH:    
            if COMPANIES_TO_SEARCH[company]["cusip"] == "": continue
            # Get percentage weight if holding for company is found
            cusip_match = re.search(re.escape(str(COMPANIES_TO_SEARCH[company]["cusip"])), fund_position, re.IGNORECASE)
            if not cusip_match: continue
            # TODO need to determine if we can use name/title for search (less precise)
            #     - tickers produce too many false positive matches by not searching for the whole name/title
            holding_percentage = re.search(r'<pctVal>(.*?)</pctVal>', fund_position)

            # Determine user value of certain holding (NAV * num shares held) and holding of lookup stock (weight % of lookup * num shares held)
            if holding_percentage:
                company_holding_amount = float(holding_percentage.group(1)) * num_shares
                with LOCK:
                    print(f"\tHolding ${company_holding_amount:,.2f} of {company} in {fund}")
                    COMPANIES_TO_SEARCH[company]["amount"] += float(company_holding_amount)
    return


def determine_portfolio_exposure():
    timer()
    global FUNDS, COMPANIES_TO_SEARCH


    db_connection = db_utils.connect()

    print(f"Companies to check exposures to: {COMPANIES_TO_SEARCH_KEYS}")

    COMPANIES_TO_SEARCH = {
        key: {"amount": 0.0, "cusip": None}
        for key in COMPANIES_TO_SEARCH_KEYS
    }

    # load corresponding cusips to use as alternative matching if necessary
    for company in COMPANIES_TO_SEARCH:
        cusip = db_utils.load_company(company, db_connection)
        if cusip == "":
            print(f"No cusip found for {company}. It will not be searched.")
        else:
            COMPANIES_TO_SEARCH[company]["cusip"] = cusip

    

    PORTFOLIO = db_utils.load_user_portfolio(USER, db_connection)
    PORTFOLIO_FLATTENED = {}

    # flatten portfolio into dictionary of unique funds (consolidated) and cumulative number of shares held of each
    for fund, num_shares in PORTFOLIO:
        PORTFOLIO_FLATTENED[fund] = PORTFOLIO_FLATTENED.get(fund, 0) + num_shares

    print(f"\n(User {USER}) flattened portfolio to calculate exposures for: {PORTFOLIO_FLATTENED}\n")

    FUNDS = db_utils.load_funds_from_cache(list(PORTFOLIO_FLATTENED.keys()), db_connection)

    # loop through dictionary of positions and lookup each COMPANY_TO_SEARCH dictionary value into that fund and update cumulative total holding
    # for searching, use legal name for now, but can also use: LEI, ISIN, FIGI
    threads = []
    for fund, num_shares in PORTFOLIO_FLATTENED.items():
        t = Thread(target=calculate_company_exposures_for_fund, args=(fund, num_shares))
        t.start()
        threads.append(t)

    [t.join() for t in threads]

    # round values in place within dictionary to cents
    for info in COMPANIES_TO_SEARCH.values():
        info["amount"] = round(info["amount"], 2)  

    print_exposures()

    db_connection.close()
    timer()
    
    return

