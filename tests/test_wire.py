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


SPRINT = """# The students bought the roof

*A dek that stays on top.*

**AAO News Service | Hardwood Bricks | Big Sky**  
**POCATELLO, Idaho**

""" + " ".join(["Word"] * 160) + """ The [Bengals](https://hardwoodbricks.com/bigsky/teams/idaho-state.html) and
[ISU](https://www.isu.edu/a) and [the paper](https://objects.lib.uidaho.edu/b).

*[File photo: campus.](https://drive.google.com/file/d/abc/view) Credit.*

### Editor’s file

- **Correction for the site desk:** The [Idaho State page](https://hardwoodbricks.com/bigsky/teams/idaho-state.html) says 1974; it is 1970.
- **File photo:** [Download](https://drive.google.com/file/d/x/view).
"""


def test_sprint_layout_cuts_editor_notes_and_flags_corrections():
    s = wire.parse_story("2026-12-19 - Pocatello - The students bought the roof.md", SPRINT)
    assert not s["problems"]
    assert s["dateline"] == "Pocatello, Idaho · Dec. 19, 2026"
    assert s["body"].startswith("*A dek that stays on top.*")
    assert "Editor" not in s["body"] and "drive.google.com" not in s["body"]
    assert len(s["corrections"]) == 1 and "1970" in s["corrections"][0]
    assert wire.team_of("", "Pocatello", s["body"]) == ("idaho-state", "bigsky")


def test_shift_receipts_are_not_stories():
    assert wire.SKIP_NAME.search("2026-12-19 - Shift 1515 - Lehigh FIU and Miami receipt.md")
    assert not wire.SKIP_NAME.search("2026-12-19 - Pocatello - The students bought the roof.md")


def test_byline_credit_and_pipe_dateline():
    text = ("# Bradley beat two seeds two ways\n\n*Dek line.*\n\n**By Lenny | AAO News Service**  \n"
            "**PEORIA, Ill. | From the archive**\n\n" + "Bradley won twice in 2006. " * 40)
    st = wire.parse_story("2026-12-19 - Peoria - Bradley beat two seeds two ways.md", text)
    assert st["dateline"].startswith("Peoria, Ill.")
    assert not any("credit" in p for p in st["problems"])


def test_named_team_skips_longer_names():
    body = "# When 56 was enough\nNorth Carolina Central beat Southeast Missouri State 73-46. North Carolina Central won."
    assert wire.named_team(body) == ("nc-central", "meac")


def test_town_beats_same_named_school():
    assert wire.team_of("", "New Haven", "# Baylor kept both box scores\nYale beat Baylor.") == ("yale", "ivy")
    assert wire.team_of("", "St George", "")[0] == "utah-tech"


def test_by_aao_credit_and_ap_dateline():
    text = ("# In Ruston, two made threes were too few\n\n*Dek.*\n\nBy AAO News Service\n\n"
            "**RUSTON, La.** App State shot 33 percent. " + "More words here. " * 80 +
            "[a](https://a.example/x) [b](https://b.example/y)\n\n---\n\n**Desk notes (not for publication):** hold.")
    st = wire.parse_story("2026-12-20 - Ruston - Two made threes were too few.md", text)
    assert st["problems"] == []
    assert st["dateline"].startswith("Ruston, La. ")
    assert st["body"].splitlines()[2].startswith("App State shot")
    assert "Desk notes" not in st["body"]


def test_editor_notes_and_art_sections_are_cut():
    body = "Story text.\n\n---\n\n**Editor notes:** Evergreen.\n"
    assert wire.editor_cut(body) == "Story text."
    body2 = "Story text.\n\n---\n\n## Art for layout\n\n**Infographic:** x\n"
    assert wire.editor_cut(body2) == "Story text."
