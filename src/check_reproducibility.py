"""Reproduce baseline and forecast tables in a temporary copy of the project."""
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from config import PROCESSED, ROOT, TABLES

TOL = 1e-9


def saved_tables():
    files = set(PROCESSED.glob("*.csv")) | set(TABLES.glob("*.csv"))
    try:
        tracked = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--",
             "data/processed/*.csv", "results/tables/*.csv"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        files.update(ROOT / name for name in tracked.stdout.split("\0") if name)
    except (OSError, subprocess.CalledProcessError):
        pass
    return sorted(files)


def committed(path):
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "show", f"HEAD:{path.relative_to(ROOT).as_posix()}"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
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
    if not files:
        print("No saved CSV tables were found to compare.")
        return False
    text, source = {}, {}
    for path in files:
        text[path] = committed(path)
        source[path] = "committed" if text[path] is not None else "on disk, not committed"
        if text[path] is None:
            text[path] = path.read_text(encoding="utf-8")
    before = {path: pd.read_csv(io.StringIO(text[path])) for path in files}

    with TemporaryDirectory(prefix="group04_reproduce_") as directory:
        staged = Path(directory)
        shutil.copytree(ROOT / "src", staged / "src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "data" / "raw", staged / "data" / "raw")
        environment = os.environ.copy()
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        environment["MPLCONFIGDIR"] = str(staged / ".matplotlib")
        environment.setdefault("OMP_NUM_THREADS", "1")
        environment.setdefault("OPENBLAS_NUM_THREADS", "1")
        for script in ("run_baseline.py", "forecast_rbf.py"):
            print(f"Running {script} in the temporary project...", flush=True)
            result = subprocess.run(
                [sys.executable, str(staged / "src" / script)], cwd=staged,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", env=environment,
            )
            if result.returncode:
                print(result.stdout)
                print(f"{script} failed with exit code {result.returncode}.")
                return False

        print(f"Compared {len(files)} saved tables with the temporary baseline and RBF runs:")
        failed = 0
        for path in files:
            generated = staged / path.relative_to(ROOT)
            msg = difference(before[path], pd.read_csv(generated)) if generated.exists() else "not written by the run"
            failed += bool(msg)
            print(f"  {'DIFFERS' if msg else 'same':<8s}{path.relative_to(ROOT)} ({source[path]})"
                  + (f": {msg}" if msg else ""))
        generated_files = list((staged / "data" / "processed").glob("*.csv"))
        generated_files += list((staged / "results" / "tables").glob("*.csv"))
        expected = {path.relative_to(ROOT) for path in files}
        for path in sorted(path for path in generated_files if path.relative_to(staged) not in expected):
            print(f"  {'NEW':<8s}{path.relative_to(staged)} (written by this run, not saved before)")
        figures = sorted(path.name for path in (staged / "results" / "figures").glob("*.png"))
        print(f"Figures redrawn in the temporary project: {', '.join(figures)}")
        if failed:
            print(f"{failed} of {len(files)} tables differ.")
        else:
            print(f"All {len(files)} tables match the saved versions to nine significant digits.")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
