#!/bin/bash
# before/after on the remaining slow fluid cases: published solver, new solver, new solver with hints
cd "$(dirname "$0")/../.."
py reviews/or/bench.py --set fluid_before_after --variants old new_split new_split_hints
