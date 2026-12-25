from mac import weekly_brief


def _game(**over):
    g = {"date": "2026-12-22T01:00Z", "md": "Dec 21", "neutral_site": True, "venue_city": "Sioux Falls",
         "broadcasts": [{"name": "ESPN+"}, {"name": "Midco Sports Plus"}],
         "home": {"name": "South Dakota State Jackrabbits", "key": None, "score": 77},
         "away": {"name": "Green Bay Phoenix", "key": None, "score": 76}}
    return {**g, **over}


def test_upcoming_carries_tv_margin_and_neutral_site():
    row = weekly_brief._upcoming(_game(model={"game_id": "1", "model": {"margin": 4.8, "spread": -4.8}}))
    assert row["tv"] == "ESPN+, Midco Sports Plus"
    assert row["model_home_margin"] == 4.8
    assert row["neutral"] is True and row["city"] == "Sioux Falls"


def test_upcoming_without_tv_or_projection():
    row = weekly_brief._upcoming(_game(broadcasts=None, model=None, neutral_site=False))
    assert row["tv"] is None and row["model_home_margin"] is None and row["neutral"] is False


def test_result_marks_neutral_site():
    assert weekly_brief._result(_game(), None)["neutral"] is True
    assert weekly_brief._result(_game(neutral_site=False), None)["neutral"] is False
