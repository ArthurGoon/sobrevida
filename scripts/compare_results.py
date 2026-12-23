"""Compare results/tables CSVs of two checkouts: largest absolute numeric difference per file.

Run: python scripts/compare_results.py OTHER_TABLES_DIR [--tables results/tables]
Files are matched by name; rows are matched by position (same key columns are expected).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def compare_file(a: Path, b: Path) -> tuple[float, str]:
    da = pd.read_csv(a, keep_default_na=False)
    db = pd.read_csv(b, keep_default_na=False)
    if da.shape != db.shape or list(da.columns) != list(db.columns):
        return float("nan"), f"shape or columns differ: {da.shape} vs {db.shape}"
    worst, where = 0.0, "-"
    for col in da.columns:
        xa = pd.to_numeric(da[col], errors="coerce")
        xb = pd.to_numeric(db[col], errors="coerce")
        if xa.isna().all() or xb.isna().all():
            if not da[col].astype(str).equals(db[col].astype(str)):
                where = f"{col}: text differs"
            continue
        d = np.nanmax(np.abs(xa.to_numpy(float) - xb.to_numpy(float)))
        if np.isfinite(d) and d > worst:
            worst, where = float(d), col
    return worst, where


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("other", type=Path, help="results/tables directory of the other checkout")
    ap.add_argument("--tables", type=Path, default=ROOT / "results" / "tables")
    args = ap.parse_args()
    names = sorted(p.name for p in args.tables.glob("*.csv") if (args.other / p.name).exists())
    if not names:
        print("no CSV in common")
        return 1
    print(f"{'file':40s} {'max abs diff':>14s}  column")
    for n in names:
        worst, where = compare_file(args.tables / n, args.other / n)
        print(f"{n:40s} {worst:14.6g}  {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
