from mac import espn


def test_score_fix_flips_winner():
    g = {"game_id": "9", "completed": True,
         "home": {"espn_id": "2244", "score": 56, "winner": False}, "away": {"espn_id": "119", "score": 66, "winner": True}}
    espn.corrected(g, {"9": {"scores": {"2244": 66, "119": 56}}})
    assert g["home"]["score"] == 66 and g["home"]["winner"] and not g["away"]["winner"]
