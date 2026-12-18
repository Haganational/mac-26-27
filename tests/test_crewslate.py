import json
from datetime import datetime, timezone

from mac import crewslate
from mac.leagues import ALL as LEAGUES


def test_slate_reads_edition_upcoming_and_scores(tmp_path, monkeypatch):
    lg = next(iter(LEAGUES.values()))
    folder = tmp_path / lg.path
    folder.mkdir(parents=True, exist_ok=True)
    g = {"game_id": "1", "date": "2026-12-19T01:00Z", "completed": False, "conference_game": True,
         "et": {"day_key": "2026-12-18", "weekday": "Fri", "time": "8:00 PM"}, "broadcasts": [{"name": "ESPN+"}],
         "home": {"key": "a", "short": "Home U", "espn_id": "9"}, "away": {"key": "b", "short": "Away St", "espn_id": "8"},
         "model": {"model": {"spread": -2.5, "total": 140.5, "home_win": 0.6}, "market": None,
                   "home": {"short": "Home U", "rt": {"rk_adj_em": 40}}, "away": {"short": "Away St", "rt": {"rk_adj_em": 60}}}}
    far = {**g, "game_id": "2", "et": {"day_key": "2027-01-30"}}
    (folder / "data.json").write_text(json.dumps({"upcoming": [g, far], "standings": [{"key": "a", "w": 9, "l": 2}]}))
    monkeypatch.setattr(crewslate, "_ap", lambda: {"8": {"rank": 20, "record": "10-1"}})
    s = crewslate.slate(tmp_path, datetime(2026, 12, 18, 4, tzinfo=timezone.utc))
    assert [x["id"] for x in s["games"]] == ["1"]
    row = s["games"][0]
    assert row["home_rec"] == "9-2" and row["away_ap"] == 20 and row["spread_src"] == "model"
    assert row["watch"] > crewslate.watch_score({**row, "spread": -20, "away_ap": None})
