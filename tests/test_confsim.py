from mac import confsim as C


def _g(h, a, done=False, hs=None, as_=None, conf=True):
    return {"conference_game": conf, "season_type": "reg", "completed": done, "neutral_site": False,
            "home": {"key": h, "espn_id": h, "score": hs}, "away": {"key": a, "espn_id": a, "score": as_}}


def test_finished_games_count_and_odds_add_up():
    games = [_g("a", "b", True, 70, 60), _g("b", "a"), _g("a", "c"), _g("c", "b"), _g("x", "a")]
    ratings = {"hca": 3.0, "teams": [{"id": "a", "adj_em": 10.0, "adj_t": 68, "games": 8},
                                      {"id": "b", "adj_em": 0.0, "adj_t": 68, "games": 8},
                                      {"id": "c", "adj_em": -10.0, "adj_t": 68, "games": 8}]}
    out = C.simulate(["a", "b", "c"], games, ratings, runs=4000)
    assert out["a"]["w"] == 1 and out["b"]["l"] == 1 and out["a"]["games_left"] == 2, "x isn't in the league"
    assert out["a"]["title"] > out["b"]["title"] > out["c"]["title"]
    assert sum(v["title"] for v in out.values()) >= 1.0, "ties share the title"
    assert all(v["top4"] == 1.0 for v in out.values()), "three teams all finish top four"
    assert out["a"]["proj_w"] + out["a"]["proj_l"] == 3


def test_home_court_and_pct():
    even = {"adj_em": 0.0, "adj_t": 68}
    assert C.win_prob(even, even, True, 3.0) == 0.5
    assert C.win_prob(even, even, False, 3.0) > 0.5
    assert [C.pct(0), C.pct(0.004), C.pct(0.42), C.pct(0.996), C.pct(1.0)] == ["–", "<1%", "42%", ">99%", "100%"]
