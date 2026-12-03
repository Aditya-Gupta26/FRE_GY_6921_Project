import argparse
import json
import shutil

import numpy as np
import pandas as pd

import clean_data
import download_data
from config import (CONTRACT_BU, COT_CSV, END, FULL_HEDGE, LIVE, PROCESSED, RAW_CSV, RAW_INFO, ROOT, SALE_BU, SEED,
                    TABLES)
from hedge_baseline import contracts, load_pairs, ols_slope, performance, weekly_ledger

WEEK_COLS = ["date", "cash", "futures", "basis", "contract_month", "contract", "label_ok", "suspect",
             "in_delivery_period", "period"]
PAIR_COLS = ["entry_date", "sale_date", "contract", "cash_entry", "cash_sale", "fut_entry", "fut_sale",
             "eligible", "reason", "period"]


def build(raw_csv=RAW_CSV):
    w = clean_data.load_weekly(raw_csv, end=None)
    p = clean_data.build_pairs(w)
    return w, p


def changed_inside_window(w, p):
    w0 = clean_data.load_weekly(RAW_CSV, END)
    p0 = clean_data.build_pairs(w0)
    w1, p1 = w[w["date"] <= END], p[p["sale_date"] <= END]

    def differ(a, b, key):
        m = a.astype(str).merge(b.astype(str), how="outer", indicator=True)
        return int(m.loc[m["_merge"] != "both", key].nunique())

    return differ(w0[WEEK_COLS], w1[WEEK_COLS], "date"), differ(p0[PAIR_COLS], p1[PAIR_COLS], "entry_date")


def live_hedge(pairs_csv):
    p = load_pairs(pairs_csv)
    train = p[p["period"] == "train"]
    N_s = contracts(ols_slope(train["dS"].to_numpy(), train["dF"].to_numpy())[0])
    rows = p.index[p["period"] == "live"].to_numpy()
    if len(rows) < 3:
        return None, None
    ledger = weekly_ledger(p, rows, N_s)
    k = CONTRACT_BU / SALE_BU
    ds, df, N_r = ledger["dS"].to_numpy(), ledger["dF"].to_numpy(), ledger["N_rolling"].to_numpy()
    dv = {
        "No hedge (0 contracts)": ds,
        f"1:1 hedge ({FULL_HEDGE} contracts)": ds - k * FULL_HEDGE * df,
        f"Static min-variance ({N_s} contracts)": ds - k * N_s * df,
        f"Rolling min-variance ({N_r.min()}-{N_r.max()} contracts)": ds - k * N_r * df,
    }
    perf, _ = performance(ds, dv, np.random.default_rng(SEED))
    perf.insert(0, "sample", f"live {ledger['entry_date'].min():%Y-%m-%d} to {ledger['sale_date'].max():%Y-%m-%d}")
    return ledger, perf


def load_extended(live=False):
    folder = LIVE if live else PROCESSED
    w = pd.read_csv(folder / "weekly_clean_extended.csv", parse_dates=["date", "fnd", "ltd"])
    p = pd.read_csv(folder / "eligibility_log_extended.csv", parse_dates=["entry_date", "sale_date", "fnd"])
    return w, p


def snapshot_note():
    info = json.loads(RAW_INFO.read_text())
    return f"our saved snapshot in data/raw/, pulled {info['retrieved_utc']} UTC"


def pull_live():
    pending, raw = LIVE / "raw_pending", LIVE / "raw"
    shutil.rmtree(pending, ignore_errors=True)
    try:
        info = download_data.download(pending / RAW_CSV.name, pending / COT_CSV.name, pending / RAW_INFO.name,
                                      verbose=False, with_cot=False)
        w, p = build(pending / RAW_CSV.name)
    except Exception:
        shutil.rmtree(pending, ignore_errors=True)
        raise
    shutil.rmtree(raw, ignore_errors=True)
    pending.rename(raw)
    source = (f"a fresh USDA pull at {info['retrieved_utc']} UTC "
              f"(dataset last updated {info['dataset_last_updated_utc']} UTC)")
    return w, p, source


def main(download=False, verbose=True):
    out_data, out_table, source = PROCESSED, TABLES, snapshot_note()
    w = p = None
    if download:
        out_data = out_table = LIVE
        try:
            w, p, source = pull_live()
        except Exception as e:
            shutil.rmtree(LIVE / "raw", ignore_errors=True)
            source = f"{snapshot_note()}, because the fresh pull failed ({type(e).__name__}: {e})"
            w = p = None
    if w is None:
        w, p = build(RAW_CSV)

    out_data.mkdir(parents=True, exist_ok=True)
    out_table.mkdir(parents=True, exist_ok=True)
    if download:
        (LIVE / "data_source.txt").write_text(f"Files in data/live/ were built from {source}\n")
    pairs_csv = out_data / "eligibility_log_extended.csv"
    w.to_csv(out_data / "weekly_clean_extended.csv", index=False, date_format="%Y-%m-%d")
    p.to_csv(pairs_csv, index=False, date_format="%Y-%m-%d")
    ledger, perf = live_hedge(pairs_csv)
    ledger_csv, check_csv = out_data / "hedge_live_weekly_ledger.csv", out_table / "live_hedge_check.csv"
    if ledger is not None:
        ledger.to_csv(ledger_csv, index=False, date_format="%Y-%m-%d")
        perf.to_csv(check_csv, index=False)
    else:
        ledger_csv.unlink(missing_ok=True)
        check_csv.unlink(missing_ok=True)
    weeks_changed, pairs_changed = changed_inside_window(w, p)

    if verbose:
        lw, lp = w[w["period"] == "live"], p[p["period"] == "live"]
        print(f"\nLive weeks after our window (data: {source})")
        if lw.empty:
            print("  no weeks after the window yet")
            return w, p, ledger, perf
        days = lw["date"].dt.day_name().value_counts().to_dict()
        other = ", ".join(f"{d:%Y-%m-%d} ({d:%A})" for d in lw.loc[lw["date"].dt.day_of_week != 4, "date"])
        print(f"  {len(lw)} weeks, {lw['date'].min():%Y-%m-%d} to {lw['date'].max():%Y-%m-%d}; quote days {days}"
              + (f"; not a Friday: {other}" if other else ""))
        for _, r in lw[~lw["label_ok"]].iterrows():
            print(f"  excluded label: {r['date']:%Y-%m-%d} '{r['contract_month']}' ({r['label_note']})")
        for i in lw.index[lw["suspect"]]:
            print(f"  suspected recording error: {w.at[i, 'date']:%Y-%m-%d} cash bid {w.at[i, 'cash']:.2f} "
                  f"(weeks before and after {w.at[i - 1, 'cash']:.2f}, {w.at[i + 1, 'cash']:.2f}); futures "
                  f"{w.at[i - 1, 'futures']:.4f}, {w.at[i, 'futures']:.4f}, {w.at[i + 1, 'futures']:.4f}; basis "
                  f"{w.at[i - 1, 'basis']:+.4f}, {w.at[i, 'basis']:+.4f}, {w.at[i + 1, 'basis']:+.4f}")
        print(f"  latest week {lw['date'].max():%Y-%m-%d} cannot be checked for a one-week spike until the next week arrives")
        print(f"  pairs with a sale after {END}: {len(lp)}, eligible {int(lp['eligible'].sum())}; "
              f"reasons for exclusion: {lp.loc[~lp['eligible'], 'reason'].value_counts().to_dict()}")
        print(f"  inside our window, {weeks_changed} weeks and {pairs_changed} pairs differ from our saved snapshot")
        if perf is not None:
            print("  hedge check on the live weeks: weekly change in effective sale price (cents/bu)")
            for _, r in perf.iterrows():
                print(f"    {r['strategy']:<40s}{r['weeks']:>4d} weeks  SD {r['sd_dV_c_bu']:6.2f}  "
                      f"VR {r['variance_reduction_pct']:6.2f}%  [{r['vr_ci_low_pct']:5.1f}, {r['vr_ci_high_pct']:5.1f}]")
            last = ledger.iloc[-1]
            print(f"  latest eligible hedge week: {last['entry_date']:%Y-%m-%d} to {last['sale_date']:%Y-%m-%d} "
                  f"({last['contract']}), rolling ratio {last['h_rolling']:.4f}, {int(last['N_rolling'])} contracts, "
                  f"proceeds ${last['proceeds_rolling_usd']:,.0f} (no hedge ${last['proceeds_none_usd']:,.0f})")
        saved = [out_data / "weekly_clean_extended.csv", pairs_csv]
        if ledger is not None:
            saved += [out_data / "hedge_live_weekly_ledger.csv", out_table / "live_hedge_check.csv"]
        print("  saved " + ", ".join(str(f.relative_to(ROOT)) for f in saved))
    return w, p, ledger, perf


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="pull the latest weeks into data/live/ first")
    main(download=parser.parse_args().download)
