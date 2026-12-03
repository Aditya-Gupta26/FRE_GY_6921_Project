import numpy as np
import pandas as pd

from config import CORN_MONTHS, END, PROCESSED, RAW_CSV, START, TABLES, period

SPIKE_C, BACK_C = 40, 5


def prev_business_day(d):
    while d.weekday() >= 5:
        d -= pd.Timedelta(days=1)
    return d


def first_notice_day(year, month):
    return prev_business_day(pd.Timestamp(year, month, 1) - pd.Timedelta(days=1))


def last_trading_day(year, month):
    return prev_business_day(pd.Timestamp(year, month, 15) - pd.Timedelta(days=1))


def listed_contracts(date):
    out = []
    for y in (date.year, date.year + 1):
        for m in sorted(CORN_MONTHS.values()):
            if last_trading_day(y, m) >= date:
                out.append((y, m))
    return out


def check_weekly(w):
    problems = []
    if w["date"].duplicated().any():
        problems.append(f"{int(w['date'].duplicated().sum())} dates appear twice with different values")
    if w.isna().any().any():
        problems.append(f"{int(w.isna().sum().sum())} missing values")
    if (w[["bid", "futures_price"]] <= 0).any().any():
        problems.append("a cash bid or futures price is not positive")
    gap = (w["basis"] - (w["bid"] - w["futures_price"])).abs().max()
    if gap > 1e-6:
        problems.append(f"the basis differs from cash bid minus futures by up to {gap:.4f} $/bu")
    if problems:
        raise ValueError("Raw data check failed: " + "; ".join(problems))


def load_weekly(raw_csv=RAW_CSV, end=END):
    raw = pd.read_csv(raw_csv, parse_dates=["date"])
    w = raw[raw["date"] >= START]
    if end is not None:
        w = w[w["date"] <= end]
    w = w[["date", "bid", "futures_price", "basis", "contract_month"]].drop_duplicates()
    check_weekly(w)
    w = w.sort_values("date").reset_index(drop=True)
    w = w.rename(columns={"bid": "cash", "futures_price": "futures"})

    rows = []
    for r in w.itertuples():
        d, lab = r.date, r.contract_month
        info = {"contract": "", "fnd": pd.NaT, "ltd": pd.NaT, "label_ok": False, "label_note": ""}
        if lab not in CORN_MONTHS:
            info["label_note"] = "nonstandard contract label"
        else:
            m = CORN_MONTHS[lab]
            y = d.year if m >= d.month else d.year + 1
            info.update(contract=f"{lab}-{y}", fnd=first_notice_day(y, m), ltd=last_trading_day(y, m))
            live = listed_contracts(d)
            if (y, m) not in live:
                info["label_note"] = "contract not trading on quote date"
            elif live.index((y, m)) > 1:
                info["label_note"] = "not one of the two nearest contracts"
            else:
                info["label_ok"] = True
        rows.append(info)
    w = pd.concat([w, pd.DataFrame(rows)], axis=1)
    w["in_delivery_period"] = w["label_ok"] & (w["date"] >= w["fnd"])
    w["suspect"] = suspected_errors(w)
    w["period"] = w["date"].dt.year.map(period)
    w.loc[w["date"] > END, "period"] = "live"
    return w


def suspected_errors(w):
    b = 100 * w["basis"]
    weekly = (w["date"].diff().dt.days == 7) & (w["date"].diff(-1).dt.days == -7)
    one_contract = (w["contract"] == w["contract"].shift()) & (w["contract"] == w["contract"].shift(-1))
    jump = (b - b.shift()).abs() >= SPIKE_C
    back = (b.shift(-1) - b.shift()).abs() <= BACK_C
    return weekly & one_contract & jump & back


def build_pairs(w):
    a, b = w.iloc[:-1].reset_index(drop=True), w.iloc[1:].reset_index(drop=True)
    p = pd.DataFrame({
        "entry_date": a["date"], "sale_date": b["date"],
        "gap_days": (b["date"] - a["date"]).dt.days,
        "entry_label": a["contract_month"], "sale_label": b["contract_month"],
        "contract": a["contract"], "fnd": a["fnd"],
        "cash_entry": a["cash"], "cash_sale": b["cash"],
        "fut_entry": a["futures"], "fut_sale": b["futures"],
        "basis_entry": a["basis"], "basis_sale": b["basis"],
    })
    reason = pd.Series("", index=p.index)
    reason[p["gap_days"] != 7] = "not exactly 7 days apart"
    same = (p["entry_label"] == p["sale_label"]) & (a["contract"] == b["contract"])
    reason[(reason == "") & ~same] = "futures contract changes within the week"
    bad = ~(a["label_ok"] & b["label_ok"])
    reason[(reason == "") & bad] = "contract label fails calendar check"
    reason[(reason == "") & (a["suspect"] | b["suspect"])] = "suspected recording error"
    reason[(reason == "") & (p["sale_date"] >= p["fnd"])] = "sale on or after first notice day"
    p["eligible"] = reason == ""
    p["reason"] = reason.where(reason != "", "eligible")
    p["period"] = p["entry_date"].dt.year.map(period)
    p.loc[p["sale_date"] > END, "period"] = "live"
    return p


def funnel(w, p):
    steps = [
        (f"Weekly observations, {w['date'].min():%Y-%m-%d} to {w['date'].max():%Y-%m-%d}", len(w)),
        ("Pairs of consecutive weeks", len(p)),
        ("Pairs exactly seven days apart", int((p["gap_days"] == 7).sum())),
        ("Same futures contract in both weeks", int(((p["gap_days"] == 7) & (p["reason"] != "futures contract changes within the week")).sum())),
        ("Contract labels pass the CBOT calendar check",
         int(p["reason"].isin(["eligible", "suspected recording error", "sale on or after first notice day"]).sum())),
        ("No suspected recording error", int(p["reason"].isin(["eligible", "sale on or after first notice day"]).sum())),
        ("Sale before first notice day (eligible)", int(p["eligible"].sum())),
    ]
    out = pd.DataFrame(steps, columns=["step", "count"])
    for per in ["train", "validation", "test", "live"]:
        if per == "live" and not (p["period"] == "live").any():
            continue
        out.loc[len(out)] = [f"Eligible pairs, {per}", int((p["eligible"] & (p["period"] == per)).sum())]
    return out


def profile(w):
    friday = w["date"] + pd.to_timedelta(4 - w["date"].dt.day_of_week, unit="D")
    missing = pd.date_range(friday.min(), friday.max(), freq="7D").difference(friday)
    b = 100 * w["basis"]
    same = (w["date"].diff().dt.days == 7) & (w["contract"] == w["contract"].shift()) & w["label_ok"] \
        & w["label_ok"].shift(fill_value=False)
    move = (b - b.shift())[same]
    big = move.index[move.abs() >= SPIKE_C]
    in_error = w["suspect"] | w["suspect"].shift(fill_value=False)
    cents = 100 * w["futures"]
    on_tick = np.isclose(cents / 0.25, (cents / 0.25).round())
    on_grid = np.isclose(cents / 0.05, (cents / 0.05).round())
    early = (w["date"].dt.year <= 2018).to_numpy()
    return {
        "gaps": w["date"].diff().dt.days.dropna().astype(int).value_counts().sort_index().to_dict(),
        "weeks": len(friday.unique()) + len(missing), "missing": missing,
        "label_changes": int((w["contract_month"] != w["contract_month"].shift()).iloc[1:].sum()),
        "big_moves": len(big), "big_flagged": int(in_error[big].sum()),
        "tick_to_2018": on_tick[early].mean(), "tick_from_2019": on_tick[~early].mean(),
        "off_tick_from_2019": int((~on_tick[~early]).sum()), "weeks_from_2019": int((~early).sum()),
        "grid": on_grid.mean(),
    }


def summary_table(w, p):
    ok = w[w["label_ok"] & ~w["suspect"]]
    e = p[p["eligible"]]
    rows = []
    for per in ["train", "validation", "test", "all"]:
        wk = ok if per == "all" else ok[ok["period"] == per]
        pr = e if per == "all" else e[e["period"] == per]
        dS, dF = 100 * (pr["cash_sale"] - pr["cash_entry"]), 100 * (pr["fut_sale"] - pr["fut_entry"])
        rows.append({"period": per, "first_week": wk["date"].min(), "last_week": wk["date"].max(), "weeks": len(wk),
                     "cash_mean": wk["cash"].mean(), "cash_min": wk["cash"].min(), "cash_max": wk["cash"].max(),
                     "futures_mean": wk["futures"].mean(), "basis_mean_c_bu": 100 * wk["basis"].mean(),
                     "basis_sd_c_bu": 100 * wk["basis"].std(), "eligible_pairs": len(pr), "sd_dS_c_bu": dS.std(),
                     "sd_dF_c_bu": dF.std(), "sd_dbasis_c_bu": (dS - dF).std(), "corr_dS_dF": dS.corr(dF)})
    return pd.DataFrame(rows)


def main(verbose=True):
    w = load_weekly()
    p = build_pairs(w)
    f = funnel(w, p)
    d = summary_table(w, p)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    w.to_csv(PROCESSED / "weekly_clean.csv", index=False, date_format="%Y-%m-%d")
    p.to_csv(PROCESSED / "eligibility_log.csv", index=False, date_format="%Y-%m-%d")
    f.to_csv(TABLES / "table1_sample_funnel.csv", index=False)
    d.to_csv(TABLES / "data_summary.csv", index=False, date_format="%Y-%m-%d")
    if verbose:
        print("Data checks")
        print(f"  {len(w)} weeks, {w['date'].nunique()} unique dates, {int(w[['cash', 'futures', 'basis']].isna().sum().sum())} missing values")
        print(f"  largest gap between basis and cash minus futures: {(w['basis'] - (w['cash'] - w['futures'])).abs().max():.1e} $/bu")
        print(f"  quote days: {w['date'].dt.day_name().value_counts().to_dict()}")
        for _, r in w[~w["label_ok"]].iterrows():
            print(f"  excluded label: {r['date']:%Y-%m-%d} '{r['contract_month']}' ({r['label_note']}), futures {r['futures']:.4f}")
        for i in w.index[w["suspect"]]:
            print(f"  suspected recording error: {w.at[i, 'date']:%Y-%m-%d} cash bid {w.at[i, 'cash']:.2f} "
                  f"(weeks before and after {w.at[i - 1, 'cash']:.2f}, {w.at[i + 1, 'cash']:.2f}); futures "
                  f"{w.at[i - 1, 'futures']:.4f}, {w.at[i, 'futures']:.4f}, {w.at[i + 1, 'futures']:.4f}; basis "
                  f"{w.at[i - 1, 'basis']:+.4f}, {w.at[i, 'basis']:+.4f}, {w.at[i + 1, 'basis']:+.4f}")
        print(f"  quotes on or after first notice day: {int(w['in_delivery_period'].sum())}")
        s = profile(w)
        print(f"  days between consecutive quotes (days: count): {s['gaps']}")
        print(f"  weeks with no quote: {len(s['missing'])} of {s['weeks']} "
              f"({', '.join(f'{d:%Y-%m-%d}' for d in s['missing'])})")
        print(f"  contract label changes between consecutive quotes: {s['label_changes']}")
        print(f"  same-contract weekly basis moves of {SPIKE_C} cents or more: {s['big_moves']}, "
              f"of which into or back out of a suspected recording error: {s['big_flagged']}")
        print(f"  futures prices on CBOT's quarter-cent tick: {100 * s['tick_to_2018']:.1f}% of weeks to 2018, "
              f"{100 * s['tick_from_2019']:.1f}% from 2019 ({s['off_tick_from_2019']} of {s['weeks_from_2019']} off the tick); "
              f"on a 0.05-cent grid: {100 * s['grid']:.1f}% of all weeks")
        print("\nData summary by period: price levels on weeks with a valid label and no suspected error ($/bu, basis in cents/bu);")
        print("weekly changes on eligible pairs (cents/bu)")
        print(f"  {'period':<11s}{'weeks':>6s}{'cash mean':>10s}{'cash range':>13s}{'basis mean':>11s}{'basis SD':>9s}"
              f"{'pairs':>6s}{'SD dS':>7s}{'SD dF':>7s}{'SD dB':>7s}{'corr':>7s}")
        for _, r in d.iterrows():
            print(f"  {r['period']:<11s}{r['weeks']:>6d}{r['cash_mean']:>10.2f}{r['cash_min']:>7.2f}-{r['cash_max']:<5.2f}"
                  f"{r['basis_mean_c_bu']:>11.2f}{r['basis_sd_c_bu']:>9.2f}{r['eligible_pairs']:>6d}{r['sd_dS_c_bu']:>7.2f}"
                  f"{r['sd_dF_c_bu']:>7.2f}{r['sd_dbasis_c_bu']:>7.2f}{r['corr_dS_dF']:>7.3f}")
        print("\nTable 1: sample funnel")
        for _, r in f.iterrows():
            print(f"  {r['step']:<55s} {r['count']:>4d}")
        print("  reasons for exclusion:", p.loc[~p["eligible"], "reason"].value_counts().to_dict())
    return w, p


if __name__ == "__main__":
    main()
