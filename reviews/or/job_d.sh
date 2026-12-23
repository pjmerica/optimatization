#!/bin/bash
# independent re-solve of the stratified sample, HiGHS 1.13 on formulation B; stops starting cases after the budget
cd "$(dirname "$0")/../.."
py reviews/or/verify.py --cases 2021:final:strict:week17:1 --sample --budget ${1:-900}
