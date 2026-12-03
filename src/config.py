from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "usda_ams_grain_basis_illinois_corn.csv"
RAW_INFO = ROOT / "data" / "raw" / "retrieval_info.json"
PROCESSED = ROOT / "data" / "processed"
LIVE = ROOT / "data" / "live"
TABLES = ROOT / "results" / "tables"
FIGURES = ROOT / "results" / "figures"

# USDA grain basis
DATASET_PAGE = "https://agtransport.usda.gov/Grain/Grain-Basis/v85y-3hep"
API_CSV = "https://agtransport.usda.gov/resource/v85y-3hep.csv"
API_META = "https://agtransport.usda.gov/api/views/v85y-3hep.json"
MARKET, MARKET_TYPE, COMMODITY = "Illinois", "Elevator Bid", "Corn"

# CFTC Commitments of Traders
COT_PAGE = "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"
COT_API = "https://publicreporting.cftc.gov/resource/72hh-3qpy.csv"
COT_CODE = "002602"
COT_CSV = ROOT / "data" / "raw" / "cftc_cot_corn_disaggregated.csv"

# sample window and split
START, END = "2010-01-08", "2025-12-26"
TRAIN_LAST_YEAR = 2019
VALID_LAST_YEAR = 2021

# hedge
SALE_BU = 50_000
CONTRACT_BU = 5_000
FULL_HEDGE = SALE_BU // CONTRACT_BU
ROLL_WINDOW = 104

CORN_MONTHS = {"Mar": 3, "May": 5, "Jul": 7, "Sep": 9, "Dec": 12}

N_BOOT = 2000
SEED = 6921


def period(year):
    if year <= TRAIN_LAST_YEAR:
        return "train"
    if year <= VALID_LAST_YEAR:
        return "validation"
    if year <= int(END[:4]):
        return "test"
    return "live"
