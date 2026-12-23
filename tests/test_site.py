"""The teams page (docs/): its data is current and its script renders every view without errors.

The page test runs tests/site_smoke.js in Node (skipped when Node is not installed): docs/app.js against the
real docs/teams_data.js in a small DOM stub, every case, overview setting, comparison, player search and old link.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def committed() -> dict:
    js = (DOCS / "teams_data.js").read_text(encoding="utf-8")
    assert js.startswith("window.BB = ") and js.rstrip().endswith(";")
    return json.loads(js[len("window.BB = "):].rstrip().rstrip(";"))


def test_page_data_is_current():
    """docs/teams_data.js matches what scripts/site.py builds from results/ now (re-run site.py if not)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("site_build", ROOT / "scripts" / "site.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fresh, old = mod.build(), committed()
    assert fresh["cases"] == len(list((ROOT / "results").glob("*/*/*.json")))
    assert old["version"] == fresh["version"], "docs/teams_data.js is out of date: run py scripts/site.py"


def test_page_data_layout():
    d = committed()
    assert d["format"] == 2
    m = d["meta"]
    for k in ("targets", "modes", "rules"):
        assert m[k] and all(x["key"] and x["label"] and x["desc"] for x in m[k]), k
    for s, S in d["seasons"].items():
        for mode, by_rule in S["cases"].items():
            assert mode in {x["key"] for x in m["modes"]}
            for rule, by_t in by_rule.items():
                assert rule in {x["key"] for x in m["rules"]}
                for t, by_slot in by_t.items():
                    assert t in {x["key"] for x in m["targets"]}
                    for slot, c in by_slot.items():
                        assert 1 <= int(slot) <= m["teams"]
                        assert len(c["r"]) + c["open"] == m["rounds"]
                        assert all(0 <= e[0] < len(S["players"]) and 0 <= e[3] < 2 ** len(m["weeks"]) for e in c["r"])


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_page_renders_every_view():
    r = subprocess.run(["node", str(ROOT / "tests" / "site_smoke.js"), str(DOCS)], capture_output=True, text=True,
                       timeout=900)
    print(r.stdout)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
