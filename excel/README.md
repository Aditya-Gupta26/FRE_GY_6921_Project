# Excel checks

This folder holds the workbook we use to independently check the proceeds calculation, and `scenario_demo.html`, a prebuilt copy of the demo page from our saved snapshot that opens in any browser without Python. `python demo/build_demo.py --output excel/scenario_demo.html` rebuilds it.

The input is `data/processed/hedge_test_weekly_ledger.csv`. It has one row per test week with the entry and
sale prices, the rolling hedge ratio, the number of contracts held, and the sale proceeds for each position.

Sale proceeds equal 50,000 times the sale-date cash bid plus 5,000 times the number of short contracts times
the decline in the futures price (`fut_entry - fut_sale`), with an increase recorded as a loss.

The Proceeds Check tab retains the original three worked examples. Test weeks covers all 168 eligible test weeks in 2022–2025. Each row checks the contract count and the unhedged, 1:1, static and rolling proceeds against the saved ledger. The rolling ratio is taken from the ledger. The independent rolling-ratio calculation and the scenario replay are described in [the demo guide](../demo/README.md).
