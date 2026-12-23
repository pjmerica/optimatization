#!/bin/bash
# tests, then the smart-split search on the slow fluid cases (old solver alongside for two of them)
cd "$(dirname "$0")/../.."
py -m pytest -q tests/ 2>&1 | tail -3
py reviews/or/bench.py --cases 2021:fluid:strict:season:1 2025:fluid:strict:season:4 --variants new_split
py reviews/or/bench.py --cases 2025:fluid:fall1:season:9 2025:fluid:strict:season:2 --variants old new_split
