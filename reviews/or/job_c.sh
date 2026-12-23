#!/bin/bash
# independent re-solve: first timing cases, then the sample within a time budget; then ties
cd "$(dirname "$0")/../.."
py -m pytest -q tests/ 2>&1 | tail -30
py reviews/or/verify.py --cases 2021:final:strict:week17:1 2020:fluid:strict:week17:8 2021:final:strict:season:1 --budget 600
py reviews/or/ties.py 2021:final:strict:week17:1 2015:final:fall1:week17:7 2024:final:strict:week17:12 2023:final:strict:weeks15_17:3
