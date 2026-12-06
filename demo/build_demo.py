"""Build the offline scenario viewer from the team's weekly USDA data."""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from config import CONTRACT_BU, FULL_HEDGE, LIVE, PROCESSED, ROLL_WINDOW, SALE_BU

WINDOWS = (52, ROLL_WINDOW, 156)


def load_scenarios(folder):
    with (folder / "eligibility_log_extended.csv").open(encoding="utf-8", newline="") as stream:
        pairs = sorted((p for p in csv.DictReader(stream) if p["eligible"] == "True"),
                       key=lambda p: p["sale_date"])
    history = []
    scenarios = []
    for p in pairs:
        entry, sale = p["entry_date"], p["sale_date"]
        cash, futures = float(p["cash_sale"]), float(p["fut_sale"])
        fut_entry = float(p["fut_entry"])
        if p["period"] in ("test", "live"):
            completed = [h for h in history if h[0] <= entry]
            ratios = {}
            for window in WINDOWS:
                sample = completed[-window:]
                if len(sample) < window:
                    continue
                ds, df = zip(*[(h[1], h[2]) for h in sample])
                variance = statistics.variance(df)
                if variance:
                    mean_s, mean_f = statistics.mean(ds), statistics.mean(df)
                    covariance = sum((s - mean_s) * (f - mean_f) for s, f in zip(ds, df)) / (window - 1)
                    ratios[window] = covariance / variance
            if len(ratios) == len(WINDOWS):
                scenarios.append(dict(entry=entry, sale=sale, period=p["period"],
                                      contract=p["contract"], cash=cash, start=fut_entry,
                                      end=futures, ratios=ratios))
        history.append((sale, cash - float(p["cash_entry"]), futures - fut_entry))
    if not scenarios:
        raise ValueError("No eligible test or live weeks have sufficient history.")
    return scenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="use files from extend_data.py --download")
    parser.add_argument("--output", type=Path, default=LIVE / "scenario_demo.html")
    args = parser.parse_args()
    folder = LIVE if args.live else PROCESSED
    source = (LIVE / "data_source.txt").read_text(encoding="utf-8").strip() if args.live else "Committed USDA snapshot"
    data = dict(rows=load_scenarios(folder), volume=SALE_BU, size=CONTRACT_BU,
                full=FULL_HEDGE, window=ROLL_WINDOW, source=source)
    template = Path(__file__).with_name("scenario.html").read_text(encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(template.replace("/*SCENARIO_DATA*/null", json.dumps(data).replace("<", r"\u003c")), encoding="utf-8")
    print(f"Open {args.output.resolve()} in a browser ({len(data['rows'])} eligible weeks).")


if __name__ == "__main__":
    main()
