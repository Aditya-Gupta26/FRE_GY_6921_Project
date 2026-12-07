# Data dictionary

All prices are in U.S. dollars per bushel ($/bu) unless a column name ends in `_c_bu` (cents per bushel)
or `_usd` (U.S. dollars for the whole 50,000-bushel sale). Dates are week-ending dates in `YYYY-MM-DD`.

## Where the data come from

| File | Source | What we keep |
|---|---|---|
| `raw/usda_ams_grain_basis_illinois_corn.csv` | USDA AMS Grain Basis dataset (https://agtransport.usda.gov/Grain/Grain-Basis/v85y-3hep) | Every week of the Illinois elevator bid for corn, 2007 to the latest week |
| `raw/cftc_cot_corn_disaggregated.csv` | CFTC Commitments of Traders, disaggregated futures only (https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy) | The last 52 weekly reports for CBOT corn (contract code 002602) |
| `raw/retrieval_info.json` | written by `src/download_data.py` | Request URLs, pull time, the time USDA last updated the dataset, row counts and date range |

`src/download_data.py` pulls both files through the public APIs; no key or login is needed. Our saved
snapshot was pulled on November 21, 2026 (13:27 UTC). It has 1,008 weeks from January 5, 2007 to
November 13, 2026, and COT reports up to November 17, 2026. Every result in our report comes from this
snapshot.

The USDA Illinois bid comes from GeoGrain. USDA describes it as an average of GeoGrain's detailed
prices for the state, so it is a statewide figure, not one elevator's bid. The futures price is the CBOT corn
contract named in `contract_month`, usually the nearby one.

## Raw USDA columns

| Column | Meaning | Used? |
|---|---|---|
| `date` | Week-ending date of the quote | Yes |
| `bid` | Illinois elevator cash bid ($/bu) | Yes, renamed `cash` |
| `futures_price` | CBOT corn futures price for `contract_month` ($/bu) | Yes, renamed `futures` |
| `basis` | `bid` minus `futures_price` ($/bu) | Yes |
| `contract_month` | Futures delivery month the basis refers to (`Mar`, `May`, `Jul`, `Sep`, `Dec`) | Yes |
| `market_name`, `market_type`, `commodity` | `Illinois`, `Elevator Bid`, `Corn` in every row (our download filter) | Checked only |
| `source` | Where USDA gets the bid (`GeoGrain Subscription` in every row) | No |
| `week`, `month`, `year` | USDA's own calendar fields. A week belongs to the month or year that holds at least four of its days, so they can differ from `date` | No, we use `date` |
| `latitude`, `longitude`, `geocoded_column` | One map point for the state | No |

## Raw COT columns

`report_date_as_yyyy_mm_dd` is the Tuesday the positions refer to and `open_interest_all` is total open
interest in contracts. The other columns are long and short positions in contracts for each trader group:
producer/merchant/processor/user (`prod_merc_*`), swap dealers (`swap_*`, `swap__*`), managed money
(`m_money_*`), other reportables (`other_rept_*`) and non-reportable small traders (`nonrept_*`).

## Processed files

`src/clean_data.py` writes the first two files for our analysis window (January 8, 2010 to December 26,
2025). `src/extend_data.py` writes the `_extended` versions with the same columns and the same rules,
up to the latest week.

### `processed/weekly_clean.csv` and `processed/weekly_clean_extended.csv` (one row per week)

| Column | Meaning |
|---|---|
| `date` | Week-ending date of the quote |
| `cash`, `futures`, `basis` | Cash bid, futures price, basis ($/bu) |
| `contract_month` | USDA's contract label |
| `contract` | The contract with its delivery year, e.g. `Mar-2010`; empty when the label is not a CBOT corn month |
| `fnd`, `ltd` | First notice day and last trading day of that contract |
| `label_ok` | True if the contract was one of the two nearest CBOT corn contracts trading on the quote date |
| `label_note` | Why a label failed: `nonstandard contract label`, `contract not trading on quote date` or `not one of the two nearest contracts` |
| `in_delivery_period` | True if the quote is on or after the contract's first notice day |
| `suspect` | True if the week is a suspected recording error (the basis jumps 40 cents or more and comes back within 5 cents the next week, on the same contract) |
| `period` | `train` (2010-2019), `validation` (2020-2021), `test` (2022-2025) or `live` (after December 26, 2025) |

### `processed/eligibility_log.csv` and `processed/eligibility_log_extended.csv` (one row per pair of consecutive weeks)

The hedge is placed in the first week (`entry`) and the corn is sold in the second (`sale`).

| Column | Meaning |
|---|---|
| `entry_date`, `sale_date`, `gap_days` | The two quote dates and the days between them |
| `entry_label`, `sale_label` | USDA contract labels in the two weeks |
| `contract`, `fnd` | Contract held and its first notice day |
| `cash_entry`, `cash_sale`, `fut_entry`, `fut_sale`, `basis_entry`, `basis_sale` | Prices in the two weeks ($/bu) |
| `eligible` | True if the pair can enter the hedge backtest |
| `reason` | `eligible`, or the first rule the pair fails: `not exactly 7 days apart`, `futures contract changes within the week`, `contract label fails calendar check`, `suspected recording error`, `sale on or after first notice day` |
| `period` | Sample the pair belongs to, by the year of `entry_date`; `live` if `sale_date` is after December 26, 2025 |

### `processed/hedge_test_weekly_ledger.csv` and `processed/hedge_live_weekly_ledger.csv` (one row per eligible hedge week)

The test ledger covers 2022-2025 (from `src/hedge_baseline.py`), the live ledger the weeks after our
window (from `src/extend_data.py`). Both use the same rules.

| Column | Meaning |
|---|---|
| `entry_date`, `sale_date`, `contract` | Hedge week and the contract held |
| `cash_entry`, `cash_sale`, `fut_entry`, `fut_sale` | Prices ($/bu) |
| `dS`, `dF` | Change in cash bid and in futures price over the week (cents/bu) |
| `rolling_window_start` | First hedge date in the 104 eligible weeks used for the rolling ratio |
| `h_rolling` | Rolling minimum-variance hedge ratio known on the hedge date |
| `N_rolling` | Contracts held by the rolling hedge: 10 times `h_rolling`, rounded, never below zero |
| `proceeds_none_usd`, `proceeds_1to1_usd`, `proceeds_static_usd`, `proceeds_rolling_usd` | Sale proceeds with 0, 10, the static number and the rolling number of short contracts: 50,000 times `cash_sale` plus 5,000 times contracts times (`fut_entry` minus `fut_sale`) |

### `processed/hedge_sensitivity_ledger.csv`

One row per test trade, holding period, estimation window and position, from `src/hedge_sensitivity.py`.
The main README describes the checks under "Hedge sensitivity checks".

| Column | Meaning |
|---|---|
| `entry_date`, `sale_date`, `contract`, `fnd` | Hedge date, sale date, the contract held throughout and its first notice day |
| `cash_entry`, `fut_entry`, `cash_sale`, `fut_sale` | Prices on the hedge date and the sale date ($/bu) |
| `dS`, `dF` | Change in cash bid and in futures price over the whole holding period (cents/bu) |
| `horizon_weeks` | Holding period in weeks (1, 2 or 4 by default) |
| `window_observations` | Eligible one-week pairs in the rolling window (52, 104 or 156 by default) |
| `strategy` | `no_hedge`, `one_to_one`, `static_min_variance` or `rolling_min_variance` |
| `contracts` | Short contracts held |
| `estimate_start`, `estimate_end`, `estimate_pairs` | First hedge date, last sale date and number of pairs behind the estimated ratio; empty and 0 for `no_hedge` and `one_to_one` |
| `h_estimated` | Estimated hedge ratio (the training-year ratio for the static position); empty for `no_hedge` and `one_to_one` |
| `dV_c_bu` | Change in effective sale price: `dS` minus 0.1 times `contracts` times `dF` (cents/bu) |
| `futures_pnl_usd` | 5,000 times `contracts` times (`fut_entry` minus `fut_sale`) |
| `sale_proceeds_usd` | 50,000 times `cash_sale` plus `futures_pnl_usd` |
| `proceeds_change_usd` | Change in proceeds against the crop's cash value on the hedge date: 500 times `dV_c_bu` |

## Fresh data for the live demo

`python src/extend_data.py --download` saves a fresh pull and its processed files to `data/live/`. That
folder is not committed, and nothing in `raw/` or `processed/` changes. The new raw files replace
`live/raw/` only if every check passes. If the pull or its checks fail, the script uses our saved snapshot
instead, says so, and removes `live/raw/` so no old pull is left behind. `live/data_source.txt` records which
data the files came from. The demo needs only the USDA series, so this pull skips the CFTC report.
