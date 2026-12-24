"""The BBM day grid: a draft day is one on which 10+ drafts started, not one that slow drafts filled."""
import pandas as pd
import pytest

from bbteams import adp_sources as srcs
from bbteams.config import PROC


@pytest.mark.parametrize("season", [2021, 2022, 2023, 2024, 2025])
def test_every_bbm_day_has_drafts_starting(season):
    path = PROC / f"season_{season}" / "adp_days.parquet"
    if not path.exists():
        pytest.skip("season not built")
    days = pd.read_parquet(path).index
    started = srcs.bbm_started_per_day(season)
    assert all(started.get(str(d), 0) >= 10 for d in days)


def test_2024_final_day_is_the_last_draft_start():
    path = PROC / "season_2024" / "adp_days.parquet"
    if not path.exists():
        pytest.skip("season not built")
    started = srcs.bbm_started_per_day(2024)
    assert max(d for d, n in started.items() if n > 0) == "2024-08-31"
    assert str(pd.read_parquet(path).index[-1]) == "2024-08-31"
