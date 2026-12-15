"""Team-level score model for NBA games: each team's points from its own scoring and its opponent's defense, learned
game by game from final scores (no player sums, no book lines).

    home points = league + offense[home] + defense[away] + home/2,   away points = league + offense[away] + defense[home] - home/2

After every final each side's miss nudges both ratings by k (an Elo-style update on points); at a new season every
rating is pulled part of the way back to average. Andrew (2026-12-07) chose to show this score next to each NBA game
sim, graded on its own, while the sims keep their player-built scores so sims and picks share the same inputs.

Why: ThePropDealer's posted NBA scores (a team-level model) missed final margins by 10.3 points, level with the closing
spread, over 182 games Nov 10-Dec 6, 2026, while our player-built sims missed by about 12.8.
"""
from __future__ import annotations

import pandas as pd

K = 0.04            # chosen on 2022-2025 finals (margin miss 10.98), checked on 2026-27: 11.0 vs DraftKings 10.6
REGRESS = 0.5       # share of last season's rating kept at a new season


def _season_of(date: pd.Timestamp) -> int:
    return date.year + 1 if date.month >= 8 else date.year


def replay(games: pd.DataFrame, k: float = K, regress: float = REGRESS) -> pd.DataFrame:
    """games: one row per game (game_date, home, away, hs, as; hs/as NaN for unplayed games), in date order. Returns
    the rows with ph/pa, the score each team was projected before tip (NaN until both teams have played 5 games)."""
    off: dict[str, float] = {}
    dfn: dict[str, float] = {}
    n: dict[str, int] = {}
    league, home_edge, season = 112.0, 2.5, None
    ph, pa = [], []
    for r in games.itertuples(index=False):
        s = _season_of(pd.Timestamp(r.game_date))
        if s != season:
            season = s
            off = {t: v * regress for t, v in off.items()}
            dfn = {t: v * regress for t, v in dfn.items()}
            n = {}
        h, a = r.home, r.away
        eh = league + off.get(h, 0) + dfn.get(a, 0) + home_edge / 2
        ea = league + off.get(a, 0) + dfn.get(h, 0) - home_edge / 2
        ready = n.get(h, 0) >= 5 and n.get(a, 0) >= 5
        ph.append(round(eh, 1) if ready else float("nan"))
        pa.append(round(ea, 1) if ready else float("nan"))
        if pd.isna(r.hs) or pd.isna(r.as_):
            continue
        dh, da = r.hs - eh, r.as_ - ea
        off[h] = off.get(h, 0) + k * dh
        dfn[a] = dfn.get(a, 0) + k * dh
        off[a] = off.get(a, 0) + k * da
        dfn[h] = dfn.get(h, 0) + k * da
        league += 0.01 * ((r.hs + r.as_) / 2 - league)
        home_edge += 0.01 * ((r.hs - r.as_) - home_edge)
        n[h], n[a] = n.get(h, 0) + 1, n.get(a, 0) + 1
    return games.assign(ph=ph, pa=pa)


def from_box(d: pd.DataFrame) -> pd.DataFrame:
    """One row per finished game from the player box (team_score, opponent_team_score, home)."""
    x = d[d.home == 1].drop_duplicates("game_id")
    return pd.DataFrame({"game_id": x.game_id.astype(str), "game_date": x.game_date, "home": x.team, "away": x.opp,
                         "hs": pd.to_numeric(x.team_score, errors="coerce"),
                         "as_": pd.to_numeric(x.opponent_team_score, errors="coerce")}).dropna(subset=["hs", "as_"])


def project(d: pd.DataFrame, slate: pd.DataFrame) -> dict[str, dict]:
    """Projected score for each slate game: {game_id: {"home": pts, "away": pts}} (empty for teams with <5 games)."""
    past = from_box(d)
    todo = pd.DataFrame({"game_id": slate.game_id.astype(str), "game_date": slate.game_date, "home": slate.home_abbreviation,
                         "away": slate.away_abbreviation, "hs": float("nan"), "as_": float("nan")})
    out = replay(pd.concat([past, todo], ignore_index=True).sort_values("game_date", kind="stable"))
    out = out[out.game_id.isin(set(todo.game_id))].dropna(subset=["ph"])
    return {r.game_id: {"home": float(r.ph), "away": float(r.pa)} for r in out.itertuples()}
