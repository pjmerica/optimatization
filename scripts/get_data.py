"""Download and prepare each season's data (stats, ADP, name matching).

  py scripts/get_data.py --seasons 2021            # one season
  py scripts/get_data.py                           # all seasons in config.SEASONS
  py scripts/get_data.py --keep-raw                # keep the big Underdog CSVs after reducing

The Underdog files are large (2021: 0.45 GB, 2022: 1.9 GB, 2023-2025: about 5 GB each). Each is
downloaded (resumable), reduced to daily ADP counts, and deleted unless --keep-raw.
After each season, read data/processed/season_{season}/review.csv.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):   # see scripts/run.py
    os.environ.setdefault(_v, "1")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams import adp_sources  # noqa: E402
from bbteams.build import build, season_dir  # noqa: E402
from bbteams.config import SEASONS, adp_source  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, nargs="*", default=SEASONS)
    ap.add_argument("--keep-raw", action="store_true")
    a = ap.parse_args()
    for s in a.seasons:
        t = time.time()
        if adp_source(s) == "bbm":
            adp_sources.bbm_daily(s, keep_raw=a.keep_raw)
        build(s)
        rev = pd.read_csv(season_dir(s) / "review.csv")
        print(f"{s}: built in {time.time() - t:.0f}s; review items: "
              f"{rev.issue.value_counts().to_dict() if len(rev) else 'none'}", flush=True)


if __name__ == "__main__":
    main()
