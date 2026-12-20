from pathlib import Path

from mac import wireindex


def test_wire_desk_lists_wire_stories_only(tmp_path: Path):
    d = tmp_path / "notes"
    d.mkdir()
    (d / "2026-12-20-aao-a-1200.md").write_text("---\nkind: wire\nwire: aao\ntitle: A wire story\nformat: article\n"
                                               "team: yale\nleague: ivy\ndate: 2026-12-20\n---\n\nNEW HAVEN, Conn. • Yale won.\n")
    (d / "2026-12-20-house-note.md").write_text("---\ntitle: House note\n---\n\nNot wire.\n")
    (d / "2026-12-20-xyz-b-1300.md").write_text("---\nwire: xyz\ntitle: Another service\nleague: mac\n---\n\nText.\n")
    stories = wireindex.build(tmp_path / "site", eds=[], notes_dir=d)
    assert [s["title"] for s in stories] == ["Another service", "A wire story"]
    yale = stories[1]
    assert yale["href"] == "ivy/articles/2026-12-20-aao-a-1200.html" and yale["team"] == "Yale"
    assert yale["dek"] == "Yale won."
    assert (tmp_path / "site/wire/aao.html").exists() and (tmp_path / "site/wire/xyz.html").exists()
    assert "Another service" in (tmp_path / "site/wire/index.html").read_text()
