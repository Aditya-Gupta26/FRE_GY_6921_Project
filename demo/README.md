# Corn hedge scenario demo

Run from the repository root with the project's Python 3.12 environment.

```sh
python demo/build_demo.py
```

Open the local HTML file printed by the command, normally `data/live/scenario_demo.html`. The file
runs offline and starts on the latest eligible sale in the saved snapshot. The `demo/scenario.html`
file is the builder's template. To use updated USDA data, install the repository requirements and run
the following commands.

```sh
python src/extend_data.py --download
python demo/build_demo.py --live
```

The source note identifies a fresh pull or cached fallback. Both routes replay completed trades
using realized sale prices. The builder explicitly reads and writes UTF-8, including on Windows
systems whose default text encoding is cp936.

## Classroom walkthrough

1. On the latest eligible week, compare the cash sale with the futures gain or loss. The 1:1 hedge sells ten 5,000-bushel contracts against 50,000 bushels of corn.
2. Choose December 12–19, 2025. Set custom short contracts to 10, then 8. Futures rose from $4.402 to $4.438, costing $180 per short contract. Total proceeds rise from $206,700 to $207,060 as the position decreases. The unhedged sale brings in $208,500.
3. Change the rolling window from 104 to 52 and then 156. The slope uses the covariance of cash and futures changes divided by the variance of futures changes. Only eligible pairs completed by entry enter the estimate. The suggested position rounds to whole contracts and has a floor of zero. The custom position stays at the number you entered.

[Play the captioned backup run](backup_run.gif). The comparison chart updates with each control. [Download the test-period risk comparison](../results/figures/hedge_verification_comparison.png).

For the Python portion of the live demonstration, run `python src/run_baseline.py`, display a saved
result, then rerun `src/hedge_sensitivity.py` with a changed `--windows` value. Use a separate demo
checkout for parameter changes. The HTML controls recalculate positions and proceeds from the
cached prices and precomputed window estimates. The GIF records this scenario walkthrough.

## Verification and conclusions

The independent window calculation reproduced the 104-observation ratio, position and rolling proceeds for 168 test weeks and 32 subsequent live weeks in the committed snapshot. The [Excel check](../excel/weekly_hedge_proceeds_check.xlsx) independently recalculates the four proceeds series on all 168 test weeks using the ledger ratios. All 672 amounts agree within half a cent.

In the [one-week test](../results/tables/table3_hedge_performance.csv), the 1:1 hedge reduced variance by 72.53% and the rolling hedge by 73.01%. The paired bootstrap interval for the 0.48 percentage-point improvement spans −1.13 to +3.27 points. The evidence supports a substantial hedging benefit and leaves the incremental benefit of rolling uncertain. Costs are excluded.

The [final forecast comparison](../results/tables/table6_forecast_test.csv) evaluates persistence,
two linear models, and two RBF models on 182 common 2022-2025 origins. The linear model with basis
has MAE 12.02 cents per bushel, compared with 12.05 for persistence. Both RBF models have higher
MAE and RMSE than persistence. The small linear-model improvement provides little support for
changing the grower's hedge decision based on the forecast. The [validation results](../results/tables/table4_forecast_validation.csv)
and [RBF tuning grids](../results/tables/rbf_tuning_with_basis.csv) document model selection.
