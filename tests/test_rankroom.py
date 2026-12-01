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
