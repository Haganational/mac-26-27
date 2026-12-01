from mac import quads as Q


def test_quad_cutoffs_by_site():
    assert [Q.quad(30, "home"), Q.quad(31, "home"), Q.quad(50, "neutral"), Q.quad(75, "away")] == [1, 2, 1, 1]
    assert [Q.quad(135, "away"), Q.quad(136, "away"), Q.quad(240, "away"), Q.quad(241, "away")] == [2, 3, 3, 4]
    assert [Q.quad(160, "home"), Q.quad(161, "home"), Q.quad(200, "neutral"), Q.quad(201, "neutral")] == [3, 4, 3, 4]


def test_net_names_match_espn_ids():
    idx = Q.espn_index()
    net = {"season": 2027, "teams": [{"school": s, "rank": i} for i, s in enumerate(
        ["Southern Ill.", "LMU (CA)", "Miami (FL)", "Miami (OH)", "St. John's (NY)", "USC Upstate", "Fla. Atlantic", "Akron"], 1)]}
    r = Q.net_by_espn(net, idx, now=2027)
    assert len(r) == 8 and r["2390"] == 3 and r["193"] == 4 and r["2006"] == 8
    assert Q.net_by_espn({**net, "season": 2026}, idx, now=2027) == {}


def test_records_sort_each_game_by_opponent_net_and_site():
    games = [
        {"date": "2026-11-10", "neutral": False, "home": {"id": "1", "pts": 70}, "away": {"id": "2", "pts": 60}},
        {"date": "2026-11-12", "neutral": True, "home": {"id": "1", "pts": 50}, "away": {"id": "3", "pts": 60}},
        {"date": "2026-11-14", "neutral": False, "home": {"id": "1", "pts": None}, "away": {"id": "2", "pts": None}},
    ]
    net = {"1": 100, "2": 25, "3": 180}
    r = Q.records(games, net)
    assert r["1"]["q"] == [[1, 0], [0, 0], [0, 1], [0, 0]], "home win over NET 25 is Q1; neutral loss to 180 is Q3"
    assert r["2"]["q"] == [[0, 0], [0, 1], [0, 0], [0, 0]], "away loss at NET 100 is Q2"
    assert r["3"]["q"][1] == [1, 0], "neutral win over NET 100 is Q2"
