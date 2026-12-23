#!/bin/bash
# independent re-solve of the last sample case (a tie case: two teams with the same season score)
cd "$(dirname "$0")/../.."
py reviews/or/verify.py --sample --budget 1 --stop 1080
