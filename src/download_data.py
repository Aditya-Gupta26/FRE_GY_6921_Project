import io
import json
import ssl
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

SSL_CONTEXT = ssl.create_default_context()
try:
    import certifi
    SSL_CONTEXT.load_verify_locations(certifi.where())
except ImportError:
    pass

from clean_data import check_weekly
from config import (API_CSV, API_META, COMMODITY, COT_API, COT_CODE, COT_CSV, COT_PAGE, DATASET_PAGE, MARKET,
                    MARKET_TYPE, RAW_CSV, RAW_INFO)

USDA_COLUMNS = ["date", "market_name", "market_type", "commodity", "bid", "contract_month", "futures_price", "basis"]
COT_COLUMNS = ["report_date_as_yyyy_mm_dd", "market_and_exchange_names", "open_interest_all",
               "prod_merc_positions_long", "prod_merc_positions_short",
               "swap_positions_long_all", "swap__positions_short_all",
               "m_money_positions_long_all", "m_money_positions_short_all",
               "other_rept_positions_long", "other_rept_positions_short",
               "nonrept_positions_long_all", "nonrept_positions_short_all"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(req, timeout=60, context=SSL_CONTEXT) as r:
        return r.read()


def check_usda(df):
    missing = [c for c in USDA_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"USDA download is missing the columns {missing}")
    if df.empty:
        raise ValueError("USDA download has no rows")
    other = (df["market_name"] != MARKET) | (df["market_type"] != MARKET_TYPE) | (df["commodity"] != COMMODITY)
    if other.any():
        raise ValueError(f"USDA download has {int(other.sum())} rows that are not the {MARKET} {MARKET_TYPE.lower()} for corn")
    check_weekly(df[["date", "bid", "futures_price", "basis", "contract_month"]].drop_duplicates())


def check_cot(df):
    missing = [c for c in COT_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"COT download is missing the columns {missing}")
    if df.empty:
        raise ValueError("COT download has no rows")


def download(raw_csv=RAW_CSV, cot_csv=COT_CSV, info_json=RAW_INFO, verbose=True, with_cot=True):
    query = {
        "$where": f"market_name='{MARKET}' AND market_type='{MARKET_TYPE}' AND commodity='{COMMODITY}'",
        "$order": "date",
        "$limit": "50000",
    }
    url = API_CSV + "?" + urllib.parse.urlencode(query)
    usda_bytes = fetch(url)
    df = pd.read_csv(io.BytesIO(usda_bytes), parse_dates=["date"])
    check_usda(df)

    meta = json.loads(fetch(API_META))
    info = {
        "dataset": "USDA AMS Grain Basis (" + DATASET_PAGE + ")",
        "filter": query["$where"],
        "request_url": url,
        "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "dataset_last_updated_utc": datetime.fromtimestamp(meta["rowsUpdatedAt"], timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "rows": len(df),
        "first_date": df["date"].min().strftime("%Y-%m-%d"),
        "last_date": df["date"].max().strftime("%Y-%m-%d"),
    }

    if with_cot:
        cot_query = {
            "$select": ",".join(COT_COLUMNS),
            "$where": f"cftc_contract_market_code='{COT_CODE}'",
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": "52",
        }
        cot_url = COT_API + "?" + urllib.parse.urlencode(cot_query)
        cot_bytes = fetch(cot_url)
        cot = pd.read_csv(io.BytesIO(cot_bytes), parse_dates=["report_date_as_yyyy_mm_dd"])
        check_cot(cot)
        info.update({
            "cot_dataset": "CFTC Commitments of Traders, disaggregated futures only (" + COT_PAGE + ")",
            "cot_request_url": cot_url,
            "cot_reports": len(cot),
            "cot_latest_report_date": cot["report_date_as_yyyy_mm_dd"].max().strftime("%Y-%m-%d"),
        })

    for path in (raw_csv, cot_csv, info_json):
        path.parent.mkdir(parents=True, exist_ok=True)
    raw_csv.write_bytes(usda_bytes)
    if with_cot:
        cot_csv.write_bytes(cot_bytes)
    info_json.write_text(json.dumps(info, indent=2) + "\n")
    if verbose:
        print(f"Saved {len(df)} weeks ({info['first_date']} to {info['last_date']}) to {raw_csv.name}")
        if with_cot:
            print(f"Saved {len(cot)} COT reports (latest {info['cot_latest_report_date']}) to {cot_csv.name}")
    return info


def main():
    download()


if __name__ == "__main__":
    main()
