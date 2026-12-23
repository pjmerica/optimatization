"""Markdown before/after table from reviews/or/bench_results.csv (fluid cases timed with the
published code, 'old', in the same job as the new code)."""
import csv
from collections import defaultdict
from pathlib import Path

rows = list(csv.DictReader(open(Path(__file__).resolve().parent / "bench_results.csv")))
by = defaultdict(dict)
for r in rows:
    by[r["case"]].setdefault(r["variant"], r)          # first measurement of each variant
cols = [("old", "published code"), ("new", "LP bounds, halves"), ("new_hints", "+ hints"),
        ("new_split", "LP bounds + smart split (kept)"), ("new_split_hints", "+ hints")]
print("| Case | " + " | ".join(c[1] for c in cols) + " | Values match | Team as published |")
print("|---|" + "---|" * (len(cols) + 2))
for case, v in by.items():
    if "old" not in v:
        continue
    cells = []
    for k, _ in cols:
        cells.append(f"{float(v[k]['seconds']):.1f} s / {v[k]['milps']}" if k in v else "")
    vm = all(r["values_match"] == "True" for r in v.values())
    tm = {r["roster_match"] for r in v.values()}
    print(f"| {case} | " + " | ".join(cells) + f" | {'yes' if vm else 'NO'} | {'yes' if tm == {'True'} else 'no (tie)' if vm else 'NO'} |")
