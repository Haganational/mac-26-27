

def test_preview_edition_and_front_lead(tmp_path):
    import json
    from datetime import date
    from mac import bigbrick
    (tmp_path / "001.json").write_text(json.dumps({"issue": 1, "date": "2026-12-07", "preview_from": "2026-12-06",
                                                    "week": ["2026-11-29", "2026-12-05"]}))
    assert bigbrick.latest(tmp_path, date(2026, 12, 5)) is None
    got = bigbrick.latest(tmp_path, date(2026, 12, 6))
    assert got and got["preview"]
    assert not bigbrick.latest(tmp_path, date(2026, 12, 7)).get("preview")
    c = {"headline": "Nobody's Home", "date": "2026-12-07", "photo": "x.jpg", "dek": "d"}
    assert bigbrick.front_lead(c, date(2026, 12, 8))["href"] == "bigbrick.html"
    assert bigbrick.front_lead(c, date(2026, 12, 9)) is None


def test_every_issue_keeps_its_page_and_card(tmp_path):
    import json
    from datetime import date
    from mac import bigbrick
    for n, d in ((1, "2026-12-07"), (2, "2026-12-14")):
        (tmp_path / f"{n:03d}.json").write_text(json.dumps({"issue": n, "date": d, "week": ["2026-11-29", "2026-12-05"],
                                                             "cover": {"kicker": "K", "headline": f"Lead {n}", "deck": "A deck."}}))
    got = bigbrick.published(tmp_path, date(2026, 12, 8))
    assert [i["issue"] for i in got] == [1]
    assert bigbrick.permalink(1) == "bigbrick-1.html"
    assert bigbrick.slug("Nobody’s Home") == "nobodys-home"
    out = tmp_path / "card.png"
    bigbrick.issue_card(out, {"no": 1, "dated": "Monday, December 7, 2026", "issue": got[0], "feature": None})
    from PIL import Image
    assert Image.open(out).size == (1200, 630)


def test_send_row_has_no_x():
    from pathlib import Path
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader(str(Path(__file__).resolve().parent.parent / "templates")), autoescape=True)
    html = env.from_string('{% from "_send.html" import send %}{{ send("https://hardwoodbricks.com/bigbrick-1.html#nobodys-home", "Nobody’s Home", "A deck.", by="Matthew Hagan") }}').render()
    assert "bsky.app" in html and "facebook.com/sharer" in html and "threads.com" in html and "mailto:" in html and "sms:" in html
    assert "x.com" not in html and "twitter" not in html
    assert "%23nobodys-home" in html


def test_due_and_awards_box(tmp_path):
    import json
    from datetime import date
    from mac import bigbrick
    (tmp_path / "001.json").write_text(json.dumps({"issue": 1, "date": "2026-12-07", "week": ["2026-11-29", "2026-12-05"]}))
    d = bigbrick.due(date(2026, 12, 14), tmp_path)
    assert d["issue"] == 2 and d["week"] == ["2026-12-06", "2026-12-12"] and not d["written"]
    (tmp_path / "002.json").write_text(json.dumps({"issue": 2, "date": "2026-12-14", "week": ["2026-12-06", "2026-12-12"]}))
    assert bigbrick.due(date(2026, 12, 15), tmp_path)["written"]
    assert bigbrick.due(date(2026, 12, 21), tmp_path)["issue"] == 3
    aw = tmp_path / "awards"
    aw.mkdir()
    p = {"rank": 1, "name": "A", "team": "T", "conf": "C", "href": "x.html", "team_href": "t.html", "ppg": 20, "rpg": 5, "apg": 3, "rank_last_week": 3}
    c = {"ballot_rank": 1, "coach": "K", "team": "T", "conf": "C", "href": "t.html", "record": "9-1", "start_rank": 200, "rank": 70, "rank_last_week": None}
    (aw / "2026-12-13.json").write_text(json.dumps({"through": "Dec 12", "poy": [p], "coy": [c]}))
    (aw / "2026-12-20.json").write_text(json.dumps({"through": "Dec 19", "poy": [], "coy": []}))
    box = bigbrick.awards_box(date(2026, 12, 14), aw)
    assert box["through"] == "Dec 12" and box["poy"][0]["move"] == "▲2" and box["coy"][0]["move"] == "new"
    assert bigbrick.awards_box(date(2026, 12, 1), aw) is None
