import contextlib
import io
import subprocess
import sys

import numpy as np
import pandas as pd

import run_baseline
from config import FIGURES, PROCESSED, ROOT, TABLES

TOL = 1e-9


def saved_tables():
    return sorted(list(PROCESSED.glob("*.csv")) + list(TABLES.glob("*.csv")))


def committed(path):
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{path.relative_to(ROOT).as_posix()}"],
                             capture_output=True, text=True, check=True)
        return out.stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def difference(a, b):
    if list(a.columns) != list(b.columns):
        return "the columns differ"
    if len(a) != len(b):
        return f"{len(a)} rows saved, {len(b)} rows now"
    for c in a.columns:
        x, y = a[c], b[c]
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            x, y = x.to_numpy(float), y.to_numpy(float)
            if not np.allclose(x, y, rtol=TOL, atol=TOL, equal_nan=True):
                return f"column {c} differs by up to {np.nanmax(np.abs(x - y)):.2e}"
        elif not x.fillna("").astype(str).equals(y.fillna("").astype(str)):
            return f"column {c} differs"
    return ""


def main():
    files = saved_tables()
    text, source = {}, {}
    for f in files:
        text[f] = committed(f)
        source[f] = "committed" if text[f] is not None else "on disk, not committed"
        if text[f] is None:
            text[f] = f.read_text()
    before = {f: pd.read_csv(io.StringIO(text[f])) for f in files}
    for f in files:
        f.unlink()
    sys.argv = sys.argv[:1]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            run_baseline.main()
    except BaseException:
        for f in files:
            if not f.exists():
                f.write_text(text[f])
        raise
    print(f"Reran the pipeline from the saved snapshot and compared {len(files)} saved tables:")
    failed = 0
    for f in files:
        msg = difference(before[f], pd.read_csv(f)) if f.exists() else "not written by the run"
        failed += bool(msg)
        print(f"  {'DIFFERS' if msg else 'same':<8s}{f.relative_to(ROOT)} ({source[f]})" + (f": {msg}" if msg else ""))
    for f in sorted(set(saved_tables()) - set(files)):
        print(f"  {'NEW':<8s}{f.relative_to(ROOT)} (written by this run, not saved before)")
    print(f"Figures redrawn: {', '.join(sorted(f.name for f in FIGURES.glob('*.png')))}")
    if failed:
        print(f"{failed} of {len(files)} tables differ. Run git diff to see the changes.")
    else:
        print(f"All {len(files)} tables match the saved versions to nine significant digits.")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
