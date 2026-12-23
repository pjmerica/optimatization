#!/bin/bash
# what a re-run would write, with and without earlier results, on the cases whose team or day moved
cd "$(dirname "$0")/../.."
py -m pytest -q tests/ 2>&1 | tail -15
py reviews/or/rerun_check.py 2025:fluid:fall1:season:9 2020:fluid:strict:week17:8 2021:fluid:strict:weeks15_17:3 2025:fluid:strict:season:4
