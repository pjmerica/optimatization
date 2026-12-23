"""Collect a snapshot season's Underdog ADP files into data/raw/underdog/{season}/.

Underdog's rankings page exports every player on a slate with his ADP at that moment. The owner
saved one most days of the 2026 draft season, in several folders and often several copies. This
finds every export of the season's slate under the folders given (identified by Underdog's ids, so
other slates are skipped), keeps one copy of each distinct export, and names it by when it was
first saved: exports/ud_rank_YYYY-MM-DDTHHMM.csv. --sheet copies the price dashboard's ADP history
(date,name,pos,team,adp,source), which fills the days with no export.

  py scripts/gather_ud_exports.py --season 2026 --sheet <ud_adp_history.csv> <folder> [<folder> ...]

Then py scripts/get_data.py --seasons 2026 rebuilds the season (bbteams/adp_sources.ud_daily).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):   # see scripts/run.py
    os.environ.setdefault(_v, "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams.adp_sources import ADP_DIR, ud_dir, ud_players  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--sheet", type=Path, help="the price dashboard's ud_adp_history.csv")
    ap.add_argument("folders", type=Path, nargs="+")
    a = ap.parse_args()

    ids = set(ud_players(a.season).src_id)
    found: dict[str, list[tuple[float, Path]]] = {}
    for root in a.folders:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in (".git", "node_modules")]
            for f in fn:
                if not f.lower().endswith(".csv"):
                    continue
                p = Path(dp) / f
                try:
                    if not {"id", "adp", "firstName", "lastName"} <= set(pd.read_csv(p, nrows=0).columns):
                        continue
                    r = pd.read_csv(p, dtype=str)
                except Exception:
                    continue
                if not len(r):
                    continue
                if r.id.isin(ids).mean() < 0.99:
                    continue                                   # another slate
                body = r[["id", "adp"]].fillna("").sort_values("id").to_csv(index=False).encode()
                found.setdefault(hashlib.sha1(body).hexdigest(), []).append((p.stat().st_mtime, p))
    dest = ud_dir(a.season) / "exports"
    dest.mkdir(parents=True, exist_ok=True)
    new = 0
    for copies in found.values():
        t, p = min(copies)                                     # first saved = when Underdog served it
        name = f"ud_rank_{dt.datetime.fromtimestamp(t):%Y-%m-%dT%H%M}.csv"
        if not (dest / name).exists():
            shutil.copy2(p, dest / name)
            new += 1
    print(f"{sum(len(c) for c in found.values())} export files, {len(found)} distinct, {new} new -> {dest}")
    if a.sheet:
        shutil.copy2(a.sheet, ud_dir(a.season) / "sheet_history.csv")
        print(f"price dashboard history -> {ud_dir(a.season) / 'sheet_history.csv'}")
    (ADP_DIR / f"ud_{a.season}_daily.parquet").unlink(missing_ok=True)     # rebuilt from these files


if __name__ == "__main__":
    main()
