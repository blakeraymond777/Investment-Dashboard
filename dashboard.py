"""Streamlit front end for the Investment-Dashboard project.
 
Drop this file next to cli.py and run:
 
    pip install streamlit
    streamlit run dashboard.py
 
Tabs
----
Portfolio       A user's positions, consolidated by fund, with N-PORT cache status.
Fund Holdings   Every position in one fund's latest N-PORT filing, with search,
                a category filter, a top-holdings chart and CSV export.
 
All database access and SEC fetching goes through the existing modules
(db_utils, data_scraping_utils, config), which are not modified.
"""
import html
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path
 
import altair as alt
import pandas as pd
import requests
import streamlit as st
 
import config
import db_utils
import data_scraping_utils
 
st.set_page_config(page_title="Investment Dashboard", layout="wide")
 
 
# --- N-PORT parsing ---------------------------------------------------------
 
def tag(text, name):
    """Contents of the first <name>...</name> in text, or ''."""
    match = re.search(rf"<{name}>\s*(.*?)\s*</{name}>", text, re.DOTALL)
    return html.unescape(match.group(1)) if match else ""
 
def attr(text, name):
    """The value attribute of <name value="..."/>, or ''."""
    match = re.search(rf'<{name}\s+value="([^"]*)"', text, re.IGNORECASE)
    return match.group(1) if match else ""
 
def number(text):
    return float(text) if text else None
 
 
def parse_holdings(nport, cusip_to_ticker):
    rows = []
    for block in re.findall(r"<invstOrSec>.*?</invstOrSec>", nport, re.DOTALL):
        cusip = tag(block, "cusip")
        if cusip in ("N/A", "000000000"):
            cusip = ""
        asset = tag(block, "assetCat")
        rows.append({
            "name": tag(block, "name"),
            "title": tag(block, "title"),
            "ticker": attr(block, "ticker") or cusip_to_ticker.get(cusip.upper(), ""),
            "weight_pct": number(tag(block, "pctVal")),
            "value_usd": number(tag(block, "valUSD")),
            "balance": number(tag(block, "balance")),
            "units": config.UNITS.get(tag(block, "units"), tag(block, "units")),
            "asset_cat": config.ASSET_CATEGORIES.get(asset, asset),
            "issuer_cat": tag(block, "issuerCat"),
            "country": tag(block, "invCountry"),
            "currency": tag(block, "curCd"),
            "cusip": cusip,
            "isin": attr(block, "isin"),
            "lei": tag(block, "lei"),
        })
    return pd.DataFrame(rows).sort_values("weight_pct", ascending=False, ignore_index=True)
 
 
# --- Database access (cache key includes the DB mtime, so writes invalidate it) ---
 
def status_text(nport, last_updated):
    if nport is None:
        return "Not fetched yet"
    age = (datetime.now() - datetime.fromisoformat(last_updated)).days
    if age > config.DB_STALE_DAYS:
        return f"Stale ({age}d old)"
    return f"Cached ({age}d old)" if age else "Cached (today)"
 
 
@st.cache_data(show_spinner=False)
def load_portfolio(user_id):
    """Return (raw position rows, positions consolidated by fund)."""
    with closing(db_utils.connect()) as conn:
        raw = pd.DataFrame(db_utils.load_user_portfolio(user_id, conn),
                           columns=["fund", "shares"])
        if raw.empty:
            return raw, raw
 
        # Group case-insensitively, keeping the first spelling for display.
        grouped = (raw.assign(key=raw["fund"].str.upper())
                   .groupby("key", sort=False)
                   .agg(fund=("fund", "first"), shares=("shares", "sum"),
                        positions=("shares", "size"))
                   .reset_index(drop=True))
 
        details = []
        for fund in grouped["fund"]:
            row = db_utils.load_fund(fund, conn)
            if not row:
                details.append(("", None, "Not in funds table", ""))
                continue
            nport, last_updated = row[0][4], row[0][5]
            details.append((
                tag(nport, "seriesName") if nport else "",
                nport.count("<invstOrSec>") if nport else None,
                status_text(nport, last_updated),
                last_updated[:16].replace("T", " ") if nport else "",
            ))
    grouped[["name", "filing_holdings", "status", "last_fetched"]] = pd.DataFrame(
        details, index=grouped.index)
    return raw, grouped.sort_values("shares", ascending=False, ignore_index=True)
 
@st.cache_data(show_spinner=False)
def load_fund_tickers():
    with closing(db_utils.connect()) as conn:
        return [row[0] for row in conn.execute("SELECT ticker FROM funds ORDER BY ticker")]
 
@st.cache_data(show_spinner=False)
def load_fund(ticker):
    """Look up one fund and parse its cached N-PORT document (if any)."""
    with closing(db_utils.connect()) as conn:
        row = db_utils.load_fund(ticker, conn)
        if not row:
            return None
        ticker, _, series_id, _, nport, last_updated = row[0]
        cusip_to_ticker = {cusip.upper(): symbol for cusip, symbol in conn.execute(
            "SELECT cusip, ticker FROM companies WHERE cusip != '' AND ticker != ''")}
 
    return {
        "ticker": ticker,
        "series_id": series_id,
        "status": status_text(nport, last_updated),
        "fetched": last_updated[:16].replace("T", " ") if nport else "",
        "has_nport": nport is not None,
        "series_name": tag(nport, "seriesName") if nport else "",
        "period_end": tag(nport, "repPdEnd") if nport else "",
        "net_assets": number(tag(nport, "netAssets")) if nport else None,
        "holdings": parse_holdings(nport, cusip_to_ticker) if nport else None,
    }
 
 
def fetch_nport(ticker, refresh):
    """Download the latest N-PORT filing into the funds table. Returns (ok, message).
 
    fetch_latest_nport_txt returns the cached document when there is one, so to
    re-fetch we blank it first and restore it if the download fails.
    """
    with closing(db_utils.connect()) as conn:
        previous = db_utils.load_fund(ticker, conn)[0][4:6]
        if refresh:
            conn.execute("UPDATE funds SET nport_document = NULL WHERE ticker = ?", (ticker,))
            conn.commit()
 
    try:
        nport = data_scraping_utils.fetch_latest_nport_txt(ticker)
    except (RuntimeError, requests.RequestException) as exc:  # e.g. USER_AGENT_EMAIL unset
        nport, error = None, str(exc)
    else:
        error = f"No N-PORT filing found for {ticker}."
 
    if nport:
        db_utils.update_existing_fund(ticker, nport)
        return True, f"Fetched the latest N-PORT filing for {ticker}."
 
    if refresh:  # put the old document back
        with closing(db_utils.connect()) as conn:
            conn.execute("UPDATE funds SET nport_document = ?, last_updated = ? WHERE ticker = ?",
                         (*previous, ticker))
            conn.commit()
    return False, error
 
 
# --- Formatting -------------------------------------------------------------
 
def money(value):
    if value is None:
        return "n/a"
    for suffix, scale in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(value) >= scale:
            return f"${value / scale:,.2f}{suffix}"
    return f"${value:,.0f}"
 
 
def chart_labels(frame):
    """Bar labels that never repeat (Altair would merge bars with the same label)."""
    seen = {}
    labels = []
    for name, ticker in zip(frame["name"], frame["ticker"]):
        label = f"{name[:32]} ({ticker})" if ticker else name[:32]
        seen[label] = seen.get(label, 0) + 1
        labels.append(label if seen[label] == 1 else f"{label} #{seen[label]}")
    return labels
 
 
# --- UI ---------------------------------------------------------------------
 
def add_position_form(user_id, expanded):
    with st.expander("Add a position", expanded=expanded):
        with st.form("add_position", clear_on_submit=True):
            c1, c2 = st.columns(2)
            fund = c1.selectbox("Fund", load_fund_tickers(), index=None,
                                placeholder="Search all funds")
            shares = c2.number_input("Shares", min_value=1, value=1, step=1)
            submitted = st.form_submit_button("Add position")
 
    if submitted:
        if not fund:
            st.error("Select a fund first.")
            return
        db_utils.insert_portfolio_position(fund, shares, user_id)
        load_portfolio.clear()
        st.session_state["portfolio_flash"] = f"Added {shares:,} shares of {fund} to user {user_id}."
        st.rerun()
 
 
def portfolio_tab(user_id, raw, portfolio):
    message = st.session_state.pop("portfolio_flash", None)
    if message:
        st.success(message)
 
    add_position_form(user_id, expanded=portfolio.empty)
 
    if portfolio.empty:
        st.info(f"No holdings found for user {user_id}. Add some with "
                f"`python cli.py add-holding {user_id} <ticker> <shares>`.")
        return
 
    with_data = portfolio["status"].str.startswith(("Cached", "Stale")).sum()
    a, b, c = st.columns(3)
    a.metric("Funds held", len(portfolio))
    b.metric("Positions", portfolio["positions"].sum())
    c.metric("Funds with N-PORT data", f"{with_data} of {len(portfolio)}")
 
    st.dataframe(
        portfolio[["fund", "name", "shares", "positions", "filing_holdings",
                   "status", "last_fetched"]],
        hide_index=True,
        column_config={
            "fund": st.column_config.TextColumn("Fund", width="small"),
            "name": "Fund name (from filing)",
            "shares": st.column_config.NumberColumn("Shares", format="localized"),
            "positions": st.column_config.NumberColumn(
                "Positions", help="Rows merged into this line", format="localized"),
            "filing_holdings": st.column_config.NumberColumn(
                "Holdings in filing", format="localized"),
            "status": "N-PORT status",
            "last_fetched": "Last fetched",
        })
    if with_data < len(portfolio):
        st.caption('Funds marked "Not fetched yet" can be downloaded from the Fund Holdings tab.')
 
 
def fund_tab(portfolio):
    flash = st.session_state.pop("flash", None)
    if flash:
        getattr(st, flash[0])(flash[1])
 
    held = portfolio["fund"].tolist() if not portfolio.empty else []
    held_keys = {fund.upper() for fund in held}
    others = [t for t in load_fund_tickers() if t.upper() not in held_keys]
    ticker = st.selectbox(
        "Fund", held + others, index=None,
        format_func=lambda t: f"{t}  (in portfolio)" if t.upper() in held_keys else t,
        placeholder="Pick a fund from your portfolio, or search all funds")
 
    if not ticker:
        st.info("Select a fund to see its holdings.")
        return
 
    fund = load_fund(ticker.strip())
    if fund is None:
        st.warning(f"`{ticker}` is not in the funds table. The table is built from the "
                   "SEC's mutual fund ticker list by `python cli.py init-db`.")
        return
 
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"{fund['ticker']}  |  Series {fund['series_id']}  |  N-PORT: {fund['status']}"
                   + (f"  |  fetched {fund['fetched']}" if fund["has_nport"] else ""))
        fetch_clicked = st.button("Re-fetch from SEC" if fund["has_nport"] else "Fetch N-PORT from SEC",
                                  key=f"fetch-{fund['ticker']}",
                                  type="secondary" if fund["has_nport"] else "primary")
    if fetch_clicked:
        with st.spinner(f"Fetching {fund['ticker']} from SEC EDGAR. This can take a minute..."):
            ok, message = fetch_nport(fund["ticker"], refresh=fund["has_nport"])
        st.cache_data.clear()
        st.session_state["flash"] = ("success" if ok else "error", message)
        st.rerun()
 
    if not fund["has_nport"]:
        st.info("No N-PORT filing is cached for this fund yet. Use the button above to download it.")
        return
 
    holdings = fund["holdings"]
    a, b, c, d = st.columns(4)
    a.metric("Holdings", f"{len(holdings):,}")
    b.metric("Net assets", money(fund["net_assets"]))
    c.metric("Top 10 weight", f"{holdings['weight_pct'].head(10).sum():.1f}%")
    d.metric("Report period end", fund["period_end"] or "n/a")
 
    # Filters
    f1, f2, f3 = st.columns([2, 2, 1])
    query = f1.text_input("Search", placeholder="Name, ticker, CUSIP or ISIN").strip().lower()
    categories = f2.multiselect("Asset category", sorted(holdings["asset_cat"].unique()),
                                placeholder="All categories")
    top_n = f3.slider("Chart: top N", 5, 50, 15)
 
    view = holdings
    if query:
        text = view[["name", "title", "ticker", "cusip", "isin"]].agg(" ".join, axis=1).str.lower()
        view = view[text.str.contains(query, regex=False)]
    if categories:
        view = view[view["asset_cat"].isin(categories)]
    if view.empty:
        st.info("No holdings match those filters.")
        return
 
    # Chart
    top = view.nlargest(top_n, "weight_pct").assign(label=lambda df: chart_labels(df))
    st.markdown(f"**Largest positions** ({len(top)} shown)")
    st.altair_chart(
        alt.Chart(top).mark_bar().encode(
            x=alt.X("weight_pct:Q", title="% of net assets"),
            y=alt.Y("label:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("name:N", title="Name"),
                     alt.Tooltip("ticker:N", title="Ticker"),
                     alt.Tooltip("weight_pct:Q", title="Weight (%)", format=".2f"),
                     alt.Tooltip("value_usd:Q", title="Value (USD)", format=",.0f")],
        ).properties(height=max(180, 26 * len(top))),
        width="stretch")

    st.divider()
 
    # Table
    st.markdown(f"**All holdings** ({len(view):,} of {len(holdings):,}, "
                f"{view['weight_pct'].sum():.1f}% of net assets)")
    columns = {
        "name": st.column_config.TextColumn("Name", width="medium"),
        "ticker": st.column_config.TextColumn("Ticker", width="small"),
        "weight_pct": st.column_config.ProgressColumn(
            "Weight", help="Percent of the fund's net assets", format="%.2f%%",
            min_value=0.0, max_value=float(view["weight_pct"].max())),
        "value_usd": st.column_config.NumberColumn("Value (USD)", format="dollar"),
        "balance": st.column_config.NumberColumn(
            "Balance", help="Shares, or principal for debt (see Units)", format="localized"),
        "units": "Units",
        "asset_cat": "Asset category",
        "country": st.column_config.TextColumn("Country", width="small"),
        "cusip": "CUSIP",
        "isin": "ISIN",
        "title": "Title",
        "issuer_cat": st.column_config.TextColumn("Issuer category", width="small"),
        "currency": st.column_config.TextColumn("Currency", width="small"),
        "lei": "LEI",
    }
    st.dataframe(view[list(columns)], hide_index=True, height=560, column_config=columns)
    st.download_button("Download CSV", view.to_csv(index=False).encode("utf-8"),
                       file_name=f"{fund['ticker']}_holdings.csv", mime="text/csv")
 
 
def main():
    st.title("Investment Dashboard")
 
    with st.sidebar:
        st.header("Settings")
        user_id = st.number_input("User ID", min_value=0, value=config.USER_ID, step=1)
        st.caption(f"Database: `{config.DATABASE_PATH.name}`")
 
    # db_utils.connect() silently creates an empty file, so check before connecting.
    if not config.DATABASE_PATH.is_file():
        st.error(f"No database found at `{config.DATABASE_PATH}`. "
                 "Create it with `python cli.py init-db`.")
        st.stop()
 
    raw, portfolio = load_portfolio(user_id)
 
    portfolio_view, fund_view = st.tabs(["Portfolio", "Fund Holdings"])
    with portfolio_view:
        portfolio_tab(user_id, raw, portfolio)
    with fund_view:
        fund_tab(portfolio)
 
 
main()