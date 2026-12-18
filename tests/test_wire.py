from datetime import datetime, timezone

from mac import notes, wire

STORY = """# One game, three tipoffs

**AAO News Service**  
Cheney, Washington · Dec. 17, 2026

""" + " ".join(["Word"] * 160) + """

The [Eastern Washington Eagles](https://hardwoodbricks.com/bigsky/teams/eastern-washington.html) host Southern Utah.
[Eastern's schedule](https://goeags.com/schedule) and [ESPN](https://www.espn.com/game/1) disagree.
"""
NAME = "2026-12-17 - 331 - Eastern Washington Eagles - One game, three tipoffs.md"


def test_parse_story():
    s = wire.parse_story(NAME, STORY)
    assert s["title"] == "One game, three tipoffs"
    assert s["dateline"] == "Cheney, Washington · Dec. 17, 2026"
    assert s["espn_id"] == "331" and s["date"] == "2026-12-17"
    assert "(/bigsky/teams/eastern-washington.html)" in s["body"]  # our own links become site-root links
    assert not s["problems"]


def test_held_without_sources_or_credit():
    s = wire.parse_story(NAME, "# Head\n\nShort piece with no credit.")
    assert any("credit" in p for p in s["problems"]) and any("source" in p for p in s["problems"])


def test_file_one_writes_wire_article(tmp_path):
    ledger, held = {}, {}
    now = datetime(2026, 12, 18, 4, 15, tzinfo=timezone.utc)
    stem = wire.file_one(NAME, STORY, "fid", "m1", ledger, held, tmp_path, now)
    assert stem == "2026-12-17-aao-one-game-three-tipoffs-2315"
    meta, body = notes.parse((tmp_path / f"{stem}.md").read_text())
    assert meta["wire"] == "aao" and meta["team"] == "eastern-washington" and meta["league"] == "bigsky"
    assert meta["format"] == "article" and meta["front"] == "no" and meta["author"] == "AAO News Service"
    assert wire.file_one(NAME, STORY, "fid", "m1", ledger, held, tmp_path, now) is None  # unchanged: skipped
    assert wire.file_one(NAME, STORY + "\nMore.", "fid", "m2", ledger, held, tmp_path, now) == stem  # same page updated


def test_by_player_follows_player_tags():
    d = {"player": None, "tags": [{"kind": "Player", "href": "bigsky/players/jane-doe-5105471.html"}]}
    assert notes.by_player([d]) == {"5105471": [d]}
