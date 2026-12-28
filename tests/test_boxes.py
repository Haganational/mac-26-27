import json
from datetime import date

from mac import boxes


def test_rotation_covers_every_league_in_five_weeks():
    seen = set()
    for i in range(5):
        seen |= set(boxes.watch_leagues(date(2026, 12, 14).fromordinal(date(2026, 12, 14).toordinal() + 7 * i)))
    assert seen == set(boxes.rotation_order())
    assert boxes.watch_leagues(date(2026, 12, 14))[:2] == ["mac", "horizon"]


def test_dial_runs_basement_left_to_penthouse_right():
    d = boxes.dial(1, 365)
    assert d["now"]["x"] > d["cx"] and abs(d["now"]["y"] - d["cy"]) < 1  # rank 1: far right
    assert d["then"]["x"] < d["cx"] and abs(d["then"]["y"] - d["cy"]) < 1  # rank 365: far left
    mid = boxes.dial(183, None)
    assert abs(mid["now"]["x"] - mid["cx"]) < 1 and mid["now"]["y"] < mid["cy"]  # straight up
    assert "then" not in mid


def _write(root, kind, day, box):
    (root / kind).mkdir(parents=True, exist_ok=True)
    (root / kind / f"{day}.json").write_text(json.dumps(box))


def test_no_repeat_is_for_teams_only(tmp_path):
    # Matthew, Dec 7 2026: "No repeat only reply to team stuff. Players stay."
    _write(tmp_path, "elevators", "2026-12-11", {"kind": "elevators", "teams": [{"key": "akron", "conf_key": "mac"}]})
    _write(tmp_path, "watch", "2026-12-14", {"kind": "watch", "leagues": [{"watch": {"key": "ohio", "name": "A. Player"}}]})
    assert boxes.highlighted(boxes.previous("elevators", date(2026, 12, 18), tmp_path)) == {"akron"}  # last Friday, not Monday
    assert boxes.previous("watch", date(2026, 12, 21), tmp_path) is None  # players may repeat


def test_check_catches_repeats_strays_and_banned_phrases(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    _write(tmp_path, "elevators", "2026-12-11", {"kind": "elevators", "teams": [{"key": "ohio", "conf_key": "mac"}]})
    teams = [{"key": k, "conf_key": c, "floor": 40 + i, "move": "11 straight wins"} for i, (k, c) in
             enumerate([("ohio", "mac"), ("akron", "mac"), ("drake", "mvc"), ("vcu", "a10"), ("utep", "cusa")])]
    _write(tmp_path, "elevators", "2026-12-18", {"kind": "elevators", "teams": teams})
    (notes / "2026-12-18-elevators.md").write_text("---\nbox: elevators/2026-12-18\n---\nOhio has won 11 straight. Here's the thing: 99 problems!\n\n*Last word: Matthew’s.*\n")
    errs = boxes.check("elevators", date(2026, 12, 18), tmp_path, notes)
    assert any("repeats" in e and "ohio" in e for e in errs)
    assert any("'99'" in e for e in errs)
    assert any("here's the thing" in e for e in errs) and any("'!'" in e for e in errs)
    assert any("last word" in e for e in errs)  # the placeholder never publishes


def test_load_adds_the_dial(tmp_path):
    _write(tmp_path, "elevators", "2026-12-18", {"kind": "elevators", "teams": [{"key": "ohio", "floor": 50, "floor_last_week": 90}]})
    box = boxes.load("elevators/2026-12-18", tmp_path)
    assert box["teams"][0]["dial"]["now"]["x"] > box["teams"][0]["dial"]["then"]["x"]
    assert boxes.load("elevators/2026-13-99", tmp_path) is None and boxes.load("nonsense") is None


def test_game_score():
    line = {"pts": 20, "fgm": 8, "fga": 15, "ftm": 4, "fta": 5, "oreb": 2, "dreb": 5, "stl": 1, "ast": 3, "blk": 1, "pf": 2, "to": 2}
    assert round(boxes._gmsc(line), 1) == 16.2
