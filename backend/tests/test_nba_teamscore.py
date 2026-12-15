"""The team-level NBA score model learns who scores and who defends from finals alone, and projects the slate."""
import numpy as np
import pandas as pd

from nba import teamscore


def _season(rng, start="2026-10-20", days=60):
    teams = ["AAA", "BBB", "CCC", "DDD"]
    strength = {"AAA": 8, "BBB": 3, "CCC": -3, "DDD": -8}   # points above average per game
    rows, gid = [], 0
    for k in range(days):
        day = pd.Timestamp(start) + pd.Timedelta(days=k)
        order = rng.permutation(teams)
        for h, a in ((order[0], order[1]), (order[2], order[3])):
            gid += 1
            hs = 112 + strength[h] + 1.5 + rng.normal(0, 8)
            as_ = 112 + strength[a] - 1.5 + rng.normal(0, 8)
            rows.append({"game_id": str(gid), "game_date": day, "home": h, "away": a, "hs": round(hs), "as_": round(as_)})
    return pd.DataFrame(rows)


def test_replay_learns_strength_and_waits_for_five_games():
    g = _season(np.random.default_rng(3))
    out = teamscore.replay(g)
    assert out.ph.iloc[:4].isna().all()                       # nobody has played 5 games yet
    late = out.iloc[-40:]
    good = late[(late.home == "AAA") & (late.away == "DDD")]
    margin = (late.ph - late.pa)
    # the best team is projected to beat the worst, and the projections beat a coin flip on winners
    assert (good.ph - good.pa > 0).all() or good.empty
    assert (((late.hs - late.as_) > 0) == (margin > 0)).mean() > 0.6


def test_project_uses_only_finished_games():
    g = _season(np.random.default_rng(4))
    d = pd.concat([
        pd.DataFrame({"game_id": g.game_id, "game_date": g.game_date, "team": g.home, "opp": g.away, "home": 1,
                      "team_score": g.hs, "opponent_team_score": g.as_}),
        pd.DataFrame({"game_id": g.game_id, "game_date": g.game_date, "team": g.away, "opp": g.home, "home": 0,
                      "team_score": g.as_, "opponent_team_score": g.hs}),
    ])
    slate = pd.DataFrame({"game_id": [999], "game_date": [g.game_date.max() + pd.Timedelta(days=1)],
                          "home_abbreviation": ["AAA"], "away_abbreviation": ["DDD"]})
    p = teamscore.project(d, slate)
    assert set(p) == {"999"}
    assert p["999"]["home"] > p["999"]["away"] + 5
