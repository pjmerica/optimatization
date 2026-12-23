#!/bin/bash
# the new solver (smart split, no hints) on the stratified sample and the four fast fluid cases:
# stage values and teams against the published results
cd "$(dirname "$0")/../.."
py reviews/or/verify.py --sample --budget 1
py reviews/or/bench.py --set sample fluid_fast --variants new_split
