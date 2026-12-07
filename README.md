# Hedging Corn Price Risk with CBOT Futures and Forecasting Illinois Cash Bids

FRE-GY 6921 Commodities: Markets and Derivatives, Group 4
Luanqi Tong, Aditya Gupta, Elif Erdogan, Yuan Zou
Repository: https://github.com/Aditya-Gupta26/FRE_GY_6921_Project

An Illinois corn grower expects to sell 50,000 bushels to an elevator in one week. We test whether a
rolling minimum-variance hedge with CBOT corn futures (ZC) stabilizes the grower's effective sale price
more than a one-for-one hedge of 10 contracts. We also test whether the current local basis improves a
one-week-ahead forecast of the Illinois cash bid.

This repository holds the data pipeline, hedge baseline and sensitivity checks, linear and
validation-tuned radial basis function (RBF) forecasts, the final 2022-2025 forecast comparison, and an
offline scenario demo built from the saved USDA data.

## Setup

The release was verified on Windows with CPython 3.12.16, NumPy 2.5.5, pandas 3.1.2, SciPy 1.18.1,
statsmodels 0.15.0, Matplotlib 3.11.2, and scikit-learn 1.9.1. Run these commands from the repository
root using the same Python environment throughout.

```
python -m pip install -r requirements.txt
python src/run_baseline.py
python src/forecast_rbf.py
python src/check_reproducibility.py
```

`run_baseline.py` rebuilds the cleaned data, hedge baseline, holding-period checks, linear validation
forecasts, figures, market snapshot, and cached live-week ledgers from `data/raw/`. It also writes
`results/baseline_summary.txt`. `forecast_rbf.py` then tunes both RBF specifications and writes the
five-model forecast test, prediction ledger, two tuning tables, and a test of each model with basis
against the same model without it. This step fits 27 validation
configurations per input set and refits at each test origin, so allow it to finish the printed grid.
Runtime depends on the machine.

The checker repeats both commands in a temporary copy of the source code and saved raw data. It
compares the rebuilt CSVs with their committed versions, or with the current files when they are
uncommitted, using relative and absolute tolerances of 1e-9. It preserves the working data and results
on success or failure. The full check includes RBF tuning and has no fixed timeout. Run it after
generating the working outputs above, or on a checkout containing the saved final outputs.

`python src/run_baseline.py --download` replaces the snapshot with a fresh pull before running. USDA adds
a new week every Friday, but our analysis window is fixed, so new weeks do not change the main results
unless USDA revises older weeks. The market snapshot and the live-week files do change. A pull on
December 1, 2026 matched every week of our snapshot.

## Data

We use the Illinois Elevator Bid series for corn from the weekly Grain Basis dataset of the USDA
Agricultural Marketing Service (https://agtransport.usda.gov/Grain/Grain-Basis/v85y-3hep). Each week
has the cash bid, the nearby CBOT futures price, the basis (cash bid minus futures price) and the
futures contract month, all in U.S. dollars per bushel.

`src/download_data.py` pulls the series through the dataset's public API with the filter
`market_name='Illinois' AND market_type='Elevator Bid' AND commodity='Corn'`. Our snapshot was taken
on November 21, 2026 and has 1,008 weeks from January 5, 2007 to November 13, 2026
(`data/raw/retrieval_info.json`). We study January 8, 2010 to December 26, 2025, which gives 811
weeks, the same count as in our initial proposal. USDA takes the bid from GeoGrain and describes it as
an average of GeoGrain's detailed prices for the state, so it is a statewide bid rather than one
elevator's.

For the market context we also pull the last 52 weekly CFTC Commitments of Traders reports for CBOT
corn (disaggregated, futures only, contract code 002602) from the CFTC public reporting API
(https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy). Our
snapshot's latest report is for positions on November 17, 2026.

`data/README.md` is our data dictionary. It lists every column of every raw and processed file, with
units.

## How we clean the data

- The run drops exact duplicate rows, then stops if a date still appears twice, any value is missing,
  any price is not positive, or the basis is not the cash bid minus the futures price. None of these
  happens in our snapshot.
- We infer each futures quote's delivery year from the quote date and contract month (a March label
  quoted in November is next year's March contract) and check it against the CBOT corn calendar.
  Four weeks fail: one nonstandard January label, and three weeks that quote a March or December
  contract after its last trading day.
- One week, June 3, 2016, has a cash bid of 4.68 between 3.94 and 4.04, while futures barely move and
  the basis jumps from -0.19 to +0.50 and back. We treat it as a recording error and exclude it. The
  rule is in `suspected_errors()` in `src/clean_data.py`.
- We form pairs of weeks exactly seven days apart. A pair enters the hedge sample only if both weeks
  quote the same futures contract and the sale happens before first notice day, so the grower is never
  holding futures in the delivery period.
- `data/processed/eligibility_log.csv` lists every pair and the reason it was kept or excluded.

The [interactive scenario demo and backup replay](demo/README.md) show how the hedge week, rolling window and short position change realized proceeds.

## Data for the live demo

Our historical results stop at December 26, 2025. The demo replays completed hedges, including 2026
weeks in the saved snapshot. `src/extend_data.py`
runs the same cleaning rules on every week up to the latest one and labels the weeks after our window
`live`. These weeks never enter the train, validation or test results.

```
python src/extend_data.py              # from our saved snapshot (also run by run_baseline.py)
python src/extend_data.py --download   # pulls the latest weeks first; use this in the demo
```

The first command writes `data/processed/weekly_clean_extended.csv`, `eligibility_log_extended.csv` and
`hedge_live_weekly_ledger.csv`, and `results/tables/live_hedge_check.csv`. The second writes the same
files to `data/live/`, which is not committed, so the files behind our report never change.
`data/live/data_source.txt` says which data the files came from. The pull checks USDA's certificate
against both the system certificates and those of the `certifi` package, because some Python installs
on macOS cannot find the system ones. If the pull
or its checks fail, for example with no internet in the room, it falls back to our saved snapshot and
says so. That is our cached copy of the data.

In code, `extend_data.load_extended()` returns the extended weeks and pairs (`live=True` after a
`--download` run). The live ledger has the same columns as the test-year ledger, so live weeks can be
checked in Excel the same way as test weeks.

In the snapshot, 2026 has 46 weeks up to November 13, and 32 eligible hedge pairs have a sale in 2026
(one of them is hedged on December 26, 2025). The same
rules catch a new error. On January 16, 2026 the futures price is 5.246 between 4.458 and 4.304, while
the cash bid does not move with it, so the basis drops to -1.216 and comes back. This time the futures
price is the mistyped one, and we exclude the week. Three holiday weeks (Good Friday, Juneteenth and
July 3) are quoted on a Thursday, so their pairs are not seven days apart and are excluded. The newest
week can only be checked for a one-week spike once the next week arrives.

## Folder structure

```
data/README.md     data dictionary
data/raw/          USDA and CFTC snapshots and pull details
data/processed/    cleaned weekly data, eligibility logs, weekly hedge ledgers (test years and live weeks)
data/live/         fresh pulls for the live demo (created by extend_data.py --download, not committed)
src/               baseline pipeline, RBF forecasting, and reproducibility checker
results/tables/    tables as CSV
results/figures/   charts as PNG
results/baseline_summary.txt   printed output of the baseline pipeline
excel/             Excel checks of the proceeds calculation
demo/              scenario builder, HTML template, and captioned backup GIF
docs/              project documents
```

## Where each result comes from

| Result | File | Code |
|---|---|---|
| Data summary by sample period (prices, basis, weekly changes) | `results/tables/data_summary.csv` | `src/clean_data.py` |
| Sample funnel (final report Table A2) | `results/tables/table1_sample_funnel.csv` | `src/clean_data.py` |
| Hedge ratio and contracts | `results/tables/table2_hedge_ratio.csv` | `src/hedge_baseline.py` |
| Hedge comparison (final report Table 1) | `results/tables/table3_hedge_performance.csv` | `src/hedge_baseline.py` |
| Linear forecast validation | `results/tables/table4_forecast_validation.csv` | `src/forecast_baseline.py` |
| Training regression coefficients | `results/tables/table5_forecast_coefficients_train.csv` | `src/forecast_baseline.py` |
| Five-model forecast test (final report Table 4) | `results/tables/table6_forecast_test.csv` | `src/forecast_rbf.py` |
| Forecasts on the 182 test origins | `results/tables/forecast_test_predictions.csv` | `src/forecast_rbf.py` |
| RBF validation grids | `results/tables/rbf_tuning_cash_only.csv`, `rbf_tuning_with_basis.csv` | `src/forecast_rbf.py` |
| Each model with basis against the same model without it (test) | `results/tables/forecast_basis_test.csv` | `src/forecast_rbf.py` |
| Cash bid, futures and basis (final report Figure 1) | `results/figures/figure1_prices_and_basis.png` | `src/make_figures.py` |
| Figure 2, hedge regression (train) | `results/figures/figure2_hedge_regression_train.png` | `src/make_figures.py` |
| Figure 3, contracts held in the test years | `results/figures/figure3_rolling_hedge_size_test.png` | `src/make_figures.py` |
| Test-period risk comparison (demo chart) | `results/figures/hedge_verification_comparison.png` | `src/make_figures.py` |
| Weekly hedge ledger, test years | `data/processed/hedge_test_weekly_ledger.csv` | `src/hedge_baseline.py` |
| Market snapshot (latest basis, COT positions) | `results/tables/table6_market_snapshot.csv` | `src/market_snapshot.py` |
| Data checks (gaps, missing weeks, excluded labels, suspected errors, futures tick) | `results/baseline_summary.txt`, "Data checks" | `src/clean_data.py` |
| Holding-period results and coverage (final report Tables 2 and 3) | `results/tables/hedge_sensitivity.csv`, `hedge_sensitivity_coverage.csv` | `src/hedge_sensitivity.py` |
| Hedge sensitivity on shared entry dates | `results/tables/hedge_sensitivity_common_entries.csv` | `src/hedge_sensitivity.py` |
| Cleaned weeks and pairs up to the latest week | `data/processed/weekly_clean_extended.csv`, `eligibility_log_extended.csv` | `src/extend_data.py` |
| Weekly hedge ledger and hedge check, live weeks after 2025 | `data/processed/hedge_live_weekly_ledger.csv`, `results/tables/live_hedge_check.csv` | `src/extend_data.py` |

Output filenames retain their original baseline numbering. The final-report exhibit numbers are
identified above. The revised proposal has its own numbering.

## Sample split

We use 2010-2019 for initial training, 2020-2021 for model selection, and 2022-2025 for the final test.
The rolling hedge uses only pairs completed by entry. Each expanding forecast fit uses only outcomes
known at its origin. Forecast errors use 81 validation origins and 182 test origins, with all five
test models evaluated on the same dates. RBF hyperparameters selected in validation stay fixed in
test while scaling, centers, and output coefficients are refitted at each origin. The grid has 27
settings per input set: 5, 10 or 20 centers, widths of 0.5, 1 or 2, and ridge penalties of 0.01, 0.1
or 1. Validation MAE chose 5 centers, width 0.5 and penalty 1 without basis, and 10 centers, width 1
and penalty 0.01 with basis.

On the test sample, persistence has MAE 12.05 cents per bushel and the linear model with basis has
MAE 12.02. Both RBF models have higher MAE and RMSE than persistence. Adding basis improves the
linear model slightly and raises RBF MAE, so its forecasting benefit is small and inconsistent across
the tested models. The saved p-values use a paired absolute-loss normal approximation without a
serial-correlation adjustment. `forecast_basis_test.csv` applies the same test to each model with
basis against the same model without it. A positive statistic means the model with basis has larger
absolute errors. Neither difference is significant (p = 0.64 for the linear model and 0.72 for the
RBF).

## Hedge sensitivity checks

Luanqi's contribution. `run_baseline.py` runs it with the default grid, and it can also be run on its
own:

```
python src/hedge_sensitivity.py
python src/hedge_sensitivity.py --horizons 1 2 4 --windows 52 104 156
```

It compares no hedge, the 10-contract hedge, the static hedge estimated on the training years, and
the rolling hedge. Every rolling ratio uses completed eligible **one-week** changes. The position
is fixed at entry for the chosen holding period. A window of 104 means 104 eligible observations,
which can span more than 104 calendar weeks.

A holding period must be a complete chain of eligible weekly pairs with the same delivery contract
throughout. Entry dates follow a fixed Friday schedule beginning January 7, 2022, spaced by the
holding period. This gives nonoverlapping trades within each horizon. Within a horizon, all windows
and all strategies use the same entry dates. Longer horizons have different samples, so differences
across horizons also reflect which dates remain eligible.

The script writes these files:

| File | Contents |
|---|---|
| `results/tables/hedge_sensitivity.csv` | Risk measures for each horizon, window and strategy |
| `results/tables/hedge_sensitivity_coverage.csv` | Candidate, scheduled and retained trade counts |
| `results/tables/hedge_sensitivity_common_entries.csv` | Risk measures restricted to entry dates shared by every selected horizon |
| `data/processed/hedge_sensitivity_ledger.csv` | Positions, estimation dates, proceeds and changes for every trade |

With the saved data and the 104-observation window, the results are:

| Holding period | Test trades | Variance reduction for 1:1 | Variance reduction for rolling |
|---|---:|---:|---:|
| 1 week | 168 | 72.53% | 73.01% |
| 2 weeks | 72 | 75.12% | 75.22% |
| 4 weeks | 25 | 56.76% | 54.78% |

Variance reduction measures the change in effective sale price relative to its entry cash value.
The `vr_minus_1to1_pp` column is the difference in variance reduction in percentage points.
The one-week, 104-observation result reproduces the existing hedge ledger. The four-week sample
has only 25 trades. Treat the grid as descriptive sensitivity and retain the prespecified
104-observation baseline when discussing the main results.

To check how much the comparison depends on which dates are eligible, the common-entry table
uses the dates retained at all three horizons. This leaves 25 entries per horizon in the default
grid. At the 104-observation window, the results are:

| Holding period | Variance reduction for 1:1 | Variance reduction for rolling |
|---|---:|---:|
| 1 week | 72.56% | 71.40% |
| 2 weeks | 69.73% | 69.65% |
| 4 weeks | 56.76% | 54.78% |

The rolling hedge's small advantage at one and two weeks in the broader samples disappears on
the shared dates. This is a descriptive check restricted to trades with an eligible four-week
exit. Each horizon still has its own exit date and unhedged variance. The CSV has headers only
when the selected horizons do not permit a matched comparison.

The analysis inherits the existing cleaning choices, retrospective roll exclusions, and exchange
calendar that skips weekends but does not adjust for exchange holidays. It excludes transaction
and margin financing costs, as the baseline does.
