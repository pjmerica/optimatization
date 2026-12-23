"""scripts/run.py's use of earlier results: hint order and the kept draft day."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run  # noqa: E402
from bbteams.model import Problem, Solution  # noqa: E402


def _write(path, ids, day="d0"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"roster": [{"player_id": i} for i in ids], "draft_day": day}))


def test_own_earlier_answer_is_the_first_hint(tmp_path, monkeypatch):
    out, res = tmp_path / "out", tmp_path / "results"
    monkeypatch.setattr(run, "OUT", out)
    monkeypatch.setattr(run, "RESULTS", res)
    prob = Problem(ids=list("abcdef"), pos=["QB"] * 6, pts={}, adp=np.ones((1, 6)))
    _write(run.out_path(2021, "fluid", "fall1", 1, "season", res), ["a", "b"])        # slot 1
    _write(run.out_path(2021, "final", "fall1", 5, "season", res), ["c", "d"])
    _write(run.out_path(2021, "fluid", "fall1", 5, "season", res), ["e", "f"])        # this case
    _write(run.out_path(2021, "fluid", "strict", 5, "season", res), ["a", "z"])       # unknown id
    h = run.hint_rosters(prob, 2021, "fluid", "fall1", 5, "season")
    assert h[0] == [4, 5]
    assert sorted(map(tuple, h)) == [(0, 1), (2, 3), (4, 5)]
    _write(run.out_path(2021, "fluid", "fall1", 5, "season", out), ["a", "c"])        # newer copy
    assert run.hint_rosters(prob, 2021, "fluid", "fall1", 5, "season")[0] == [0, 2]


def test_kept_day_only_for_the_same_team_legal_that_day():
    # two players, picks 1 and 13; day 0: both available early; day 1: player b gone
    adp = np.array([[1.0, 20.0], [1.0, 0.0], [1.0, 30.0]])
    prob = Problem(ids=["a", "b"], pos=["QB", "RB"], pts={}, adp=adp, days=["d0", "d1", "d2"])
    sol = Solution([0, 1], 2, [1.0], ["optimal"], [0.0], 0.0)
    prev = {"roster": [{"player_id": "a"}, {"player_id": "b"}], "draft_day": "d0"}
    assert run.keep_day(prob, sol, prev, [1, 13], 0.0) == 0
    prev["draft_day"] = "d1"                                   # b not in the pool on d1
    assert run.keep_day(prob, sol, prev, [1, 13], 0.0) == 2
    prev["draft_day"] = "d0"
    prev["roster"] = [{"player_id": "a"}]                      # another team
    assert run.keep_day(prob, sol, prev, [1, 13], 0.0) == 2
    assert run.keep_day(prob, sol, None, [1, 13], 0.0) == 2
    assert run.keep_day(prob, sol, {"draft_day": "x", "roster": []}, [1, 13], 0.0) == 2
