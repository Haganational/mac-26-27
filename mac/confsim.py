"""Projected conference standings: every remaining league game played 10,000 times (Matthew, Dec 1 2026).

Each game's home win chance comes from our ratings: the efficiency gap times the expected pace, plus home
court on a home floor, against the model's usual 12-point spread of outcomes. Each run also redraws every
team's true strength around our rating (wider early in the season), so the odds carry our own uncertainty. Finished league games count as
played. Out of every run we keep each team's league wins, whether it finished first (ties share the title,
as leagues do), and its finishing spot (ties broken by coin flip, since every league's tiebreakers differ).

    proj      the average league record, rounded
    title     share of runs a team finished first or tied for first
    top4      share of runs it finished in the top four (the bye line in most leagues)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

RUNS = 10_000
SIGMA = 12.0  # the model's margin spread (ratings.Params.sigma_margin)
# How unsure we are of a team's true rating (points per 100 possessions): about 3.7 after 7 games, 2.5 after 24.
# Drawn once per team per run, so a team that is better than we think is better in every game of that run.
# Without it, December odds come out far too sure of themselves.
RATING_SD = 5.0
RATING_SD_GAMES = 8.0


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def win_prob(home: dict[str, Any] | None, away: dict[str, Any] | None, neutral: bool, hca: float,
             sigma: float = SIGMA) -> float:
    """Home team's chance to win from two ratings.json rows (None = an unrated team, treated as average)."""
    em_h = home["adj_em"] if home else 0.0
    em_a = away["adj_em"] if away else 0.0
    pace = ((home or {}).get("adj_t", 68.0) + (away or {}).get("adj_t", 68.0)) / 2
    margin = (em_h - em_a) * pace / 100 + (0.0 if neutral else hca)
    return _phi(margin / sigma)


def simulate(teams: list[str], games: list[dict[str, Any]], ratings: dict[str, Any], runs: int = RUNS,
             seed: int = 7) -> dict[str, dict[str, Any]]:
    """teams: our keys in this league. games: schedule.json rows (conference_game ones are used).
    ratings: ratings.json. Returns {key: {"w", "l", "proj_w", "proj_l", "title", "top4", "games_left"}}."""
    idx = {k: i for i, k in enumerate(teams)}
    by_id = {t["id"]: t for t in ratings.get("teams", [])}
    hca = float(ratings.get("hca") or 0.0)
    n = len(teams)
    done = np.zeros(n)
    played = np.zeros(n)
    left_h, left_a, probs = [], [], []
    for g in games:
        if not g.get("conference_game") or g.get("season_type", "reg") != "reg":
            continue
        h, a = g["home"].get("key"), g["away"].get("key")
        if h not in idx or a not in idx:
            continue
        if g.get("completed"):
            hs, as_ = g["home"].get("score"), g["away"].get("score")
            if hs is None or as_ is None:
                continue
            done[idx[h] if hs > as_ else idx[a]] += 1
            played[idx[h]] += 1
            played[idx[a]] += 1
        else:
            rh, ra = by_id.get(g["home"].get("espn_id")), by_id.get(g["away"].get("espn_id"))
            left_h.append(idx[h])
            left_a.append(idx[a])
            em_h, em_a = (rh or {}).get("adj_em", 0.0), (ra or {}).get("adj_em", 0.0)
            pace = ((rh or {}).get("adj_t", 68.0) + (ra or {}).get("adj_t", 68.0)) / 2
            probs.append(((em_h - em_a) * pace / 100 + (0.0 if g.get("neutral_site") else hca), pace))
    rng = np.random.default_rng(seed)
    total = np.tile(done, (runs, 1))
    if probs:
        games_in = np.array([(by_id.get(_espn(games, k)) or {}).get("games", 0) for k in teams], dtype=float)
        sd = RATING_SD * np.sqrt(RATING_SD_GAMES / (RATING_SD_GAMES + games_in))
        shock = rng.standard_normal((runs, n)) * sd  # points per 100 possessions, one draw per team per run
        lh, la = np.array(left_h), np.array(left_a)
        base = np.array([m for m, _ in probs])
        pace = np.array([p for _, p in probs])
        margin = base + (shock[:, lh] - shock[:, la]) * pace / 100
        home_won = rng.standard_normal(margin.shape) * SIGMA < margin
        for j in range(len(probs)):  # a few hundred columns at most; each is a vectorized add over all runs
            total[:, lh[j]] += home_won[:, j]
            total[:, la[j]] += ~home_won[:, j]
    best = total.max(axis=1, keepdims=True)
    title = (total == best).mean(axis=0)
    jitter = rng.random((runs, n)) * 0.5  # coin-flip tiebreaks
    order = np.argsort(-(total + jitter), axis=1)
    place = np.empty_like(order)
    rows = np.arange(runs)[:, None]
    place[rows, order] = np.arange(n)[None, :]
    top4 = (place < 4).mean(axis=0)
    sched = np.zeros(n)
    for i in left_h + left_a:
        sched[i] += 1
    sched += played
    out = {}
    for k, i in idx.items():
        w = float(total[:, i].mean())
        out[k] = {"w": int(done[i]), "l": int(played[i] - done[i]), "proj_w": round(w), "proj_l": round(sched[i] - w),
                  "title": float(title[i]), "top4": float(top4[i]), "games_left": int(sched[i] - played[i]),
                  "exp_w": w}
    return out


def _espn(games: list[dict[str, Any]], key: str) -> str | None:
    for g in games:
        for side in ("home", "away"):
            if g[side].get("key") == key:
                return g[side].get("espn_id")
    return None


def pct(x: float) -> str:
    """Odds as a reader wants them: <1%, >99%, else whole percent."""
    if x <= 0:
        return "–"
    if x < 0.01:
        return "<1%"
    if x > 0.99 and x < 1:
        return ">99%"
    return f"{round(x * 100)}%"
