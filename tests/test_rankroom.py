from mac import rankroom as R


def _row(**kw):
    base = {"games": 8, "ours": 50, "net": 50, "ap": None, "coaches": None, "votes": 0,
            "road_w": 0, "close_l": 0, "margin": 5.0, "q12_w": 0}
    return {**base, **kw}


def test_reasons_come_from_the_games():
    assert R.reason(_row(games=4))[0] == "Small sample"
    assert R.reason(_row(ours=90, net=60, ap=20))[0] == "Poll lag"
    assert R.reason(_row(ours=30, net=35))[0] == "Under the radar"
    assert R.reason(_row(ours=30, net=35, votes=12)) is None, "getting votes is not under the radar"
    assert R.reason(_row(ours=90, net=60, road_w=3))[0] == "Road-tested"
    assert R.reason(_row(ours=90, net=60, q12_w=2))[0] == "Résumé over margin"
    assert R.reason(_row(ours=90, net=60))[0] == "Winning close"
    assert R.reason(_row(ours=60, net=90, margin=15))[0] == "Margin-driven"
    assert R.reason(_row(ours=60, net=90, close_l=2))[0] == "Close losses"
    assert R.reason(_row(ours=60, net=90))[0] == "Tough schedule"
    assert R.reason(_row(ours=60, net=70)) is None, "a small gap needs no explaining"
    assert R.reason(_row(ours=60, net=None)) is None


def test_profile_counts_road_wins_and_close_losses():
    games = [{"neutral": False, "home": {"id": "1", "pts": 60}, "away": {"id": "2", "pts": 64}},
             {"neutral": True, "home": {"id": "3", "pts": 60}, "away": {"id": "2", "pts": 70}},
             {"neutral": False, "home": {"id": "2", "pts": 70}, "away": {"id": "1", "pts": 66}},
             {"neutral": False, "home": {"id": "2", "pts": None}, "away": {"id": "1", "pts": None}}]
    p = R._profile(games)
    assert p["2"] == {"road_w": 1, "close_l": 0, "games": 3}, "a neutral-site win isn't a road win"
    assert p["1"] == {"road_w": 0, "close_l": 2, "games": 2}


def test_wab_pays_more_for_hard_wins():
    teams = [{"id": str(i), "adj_em": 30.0 - i, "adj_t": 68, "rk_adj_em": i} for i in range(1, 61)]
    ratings = {"hca": 3.0, "teams": teams}
    games = [{"neutral": False, "home": {"id": "1", "pts": 60}, "away": {"id": "50", "pts": 70}},   # 50 wins at 1
             {"neutral": False, "home": {"id": "51", "pts": 70}, "away": {"id": "60", "pts": 60}}]  # 51 beats 60 at home
    w = R.wab(games, ratings)
    assert w["50"] > 0.6, "a road win at the best team is nearly a full win above bubble"
    assert 0 < w["51"] < 0.3, "a home win over a weak team banks little"
    assert w["1"] < -0.6, "a home loss to a bubble-or-worse team costs nearly a full win"
    assert R.wab(games, {"teams": teams[:10]}) == {}


def test_ladder_counts_only_games_against_other_leagues():
    from mac.leagues import ALL
    mac = [t for t in ALL["mac"].teams][:2]
    hz = ALL["horizon"].teams[0]
    ratings = {"teams": [{"id": t.espn_id, "adj_em": e, "rk_adj_em": r} for t, e, r in ((mac[0], 5.0, 80), (mac[1], 1.0, 150), (hz, -2.0, 200))]}
    games = [{"home": {"id": mac[0].espn_id, "pts": 70}, "away": {"id": mac[1].espn_id, "pts": 60}},
             {"home": {"id": hz.espn_id, "pts": 70}, "away": {"id": mac[1].espn_id, "pts": 60}}]
    lad = {c["conf"]: c for c in R.ladder(games, ratings)}
    assert (lad["mac"]["nc_w"], lad["mac"]["nc_l"]) == (0, 1) and (lad["horizon"]["nc_w"], lad["horizon"]["nc_l"]) == (1, 0)
    assert lad["mac"]["best"] == mac[0].short and lad["mac"]["top100"] == 1 and lad["mac"]["rank"] < lad["horizon"]["rank"]


def test_tone_flags_colors_that_vanish_on_either_page():
    assert R.tone("#000000") == "dark" and R.tone("#0F2439") == "dark"
    assert R.tone("#FFFFFF") == "light" and R.tone("#fff") == "light"
    assert R.tone("#a8441c") == "" and R.tone("nope") == ""
