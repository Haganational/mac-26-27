from mac import mornin


def test_first_sentence_skips_abbreviations():
    t = 'Awards went to Austin Peay, per uacsports.com ("Govs", Dec. 8). Next one.'
    assert mornin.first_sentence(t) == 'Awards went to Austin Peay, per uacsports.com ("Govs", Dec. 8).'
    assert mornin.first_sentence("Tonight, 10 p.m. ET on YouTube. More.", 1) == "Tonight, 10 p.m. ET on YouTube."


def test_final_say_from_the_pick_side():
    assert mornin.final_say({"kind": "side", "side": "home", "final": "60-63"}) == "won 63-60"
    assert mornin.final_say({"kind": "side", "side": "away", "final": "51-83"}) == "lost 51-83"
    assert mornin.final_say({"kind": "total", "side": "over", "final": "70-80"}) == "total 150"


def _data(plays=(), papers=()):
    card = {"day": "2026-12-11", "as_of": "2026-12-11T12:52:00+00:00", "games": 5, "priced": 5, "plays": list(plays)}
    return {"day": "2026-12-11", "card": card, "yesterday": {"plays": []}, "ledger": [], "papers": list(papers), "issue_no": 3}


def test_no_play_day_renders_and_keeps_the_warning():
    d = _data()
    h, t = mornin.html_body(d), mornin.text(d)
    assert "Model leans, not locks" in h and "1-800-GAMBLER" in h and "1-800-GAMBLER" in t
    assert mornin.subject(d) == "Mid-Mornin': no play today"


def test_paper_block_links_and_circle():
    pp = {"key": "bigsky", "short": "Big Sky", "paper": "The Clark Fork Mercury", "accent": "#26425a", "edition": 3,
          "href": "https://hardwoodbricks.com/bigsky/weekly/003.html", "kicker": "Flagstaff says no",
          "headline": "NAU routs **Montana State**", "deck": "Deck.", "bites": [{"headline": "Weber", "body": "Won."}],
          "circle": {"headline": "Montana State at San Diego State", "body": "Tonight."}}
    d = _data(papers=[pp])
    h = mornin.html_body(d)
    assert "bigsky/weekly/003.html" in h and "<b>Montana State</b>" in h and "CIRCLE IT" in h
    assert "Read the full Clark Fork Mercury" in h
    assert mornin.subject(d).endswith("+ Big Sky")


def test_plate_img_or_text_fallback():
    d = _data()
    assert 'src="cid:att0"' in mornin.html_body(d)
    h = mornin.html_body(d, None)
    assert "cid:att0" not in h and "HARDWOOD BRICKS PRESENTS" in h


def test_ticker_items():
    d = _data()
    t = mornin.ticker(d)
    assert t[0]["k"] == "Top play" and "None today" in t[0]["v"]


def test_top_column_and_fieldhouse_bites_lead_the_issue():
    d = _data()
    d["top"] = [{"title": "His column", "author": "Matthew Hagan", "league": "", "column": True, "href": "https://x/c",
                 "bite": "", "html": "<p>Words <a href='#'>here</a>.</p>", "text": "Words here."},
                {"title": "A note", "author": "", "league": "MAC", "column": False, "href": "https://x/n",
                 "bite": "Two sentences.", "html": "", "text": ""}]
    h = mornin.html_body(d)
    assert h.index("From the Editor") < h.index("From the Fieldhouse") < h.index("The Numbers")
    assert "Read the note" in h and "https://x/n" in h
    t = mornin.text(d)
    assert t.index("FROM THE EDITOR") < t.index("THE NUMBERS")


def test_web_issue_swaps_plate_and_reply_box():
    d = _data()
    w = mornin.html_body(d, web=True)
    assert w.startswith("<table") and "<!--PLATE-->" in w and "<!--SIGNUP-->" in w and "Hit reply" not in w
    assert "mmn-track" in mornin.plate_html(d)


def test_front_lead_window_is_press_to_half_past_seven(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone
    monkeypatch.setattr(mornin, "ISSUES", tmp_path)
    d = _data()
    d["ticker"] = [{"k": "Top play", "v": "None"}]
    (tmp_path / "2026-12-11.json").write_text(json.dumps(d))
    at = lambda h, m: datetime(2026, 12, 11, h, m, tzinfo=timezone.utc)  # noqa: E731  (ET = UTC-5)
    assert mornin.front_lead(at(12, 51)) is None
    assert mornin.front_lead(at(12, 52))["href"] == "morning/2026-12-11.html"
    assert mornin.front_lead(at(23, 59)) is not None
    assert mornin.front_lead(at(0, 31).replace(day=12)) is None


def test_front_rotation_puts_the_issue_first():
    from datetime import datetime, timezone
    from mac import hub
    mm = {"title": "T", "dek": "D", "href": "morning/2026-12-11.html", "plate": "<div></div>", "no": 3}
    pin = {"label": "Article", "title": "P", "href": "articles/p.html", "league": "", "photo": "", "dek": "", "author": "",
           "until_ms": 0, "article": True}
    r = hub.front_rotation(pin, None, [], [], datetime(2026, 12, 11, 15, tzinfo=timezone.utc), mornin=mm)
    assert r[0]["href"] == "morning/2026-12-11.html" and r[0]["plate"] and r[1]["href"] == "articles/p.html"


def test_on_the_air_block_links_the_daily_show():
    d = _data()
    d["pod"] = {"title": "The Lock Call: Friday, December 11", "blurb": "Brett covers 36.", "length": "3:30", "today": False,
                "audio": "https://hardwoodbricks.com/static/podcast/lock-call-2026-12-11.mp3",
                "page": mornin.POD_PAGE, "spotify": mornin.SPOTIFY}
    h, t = mornin.html_body(d), mornin.text(d)
    assert "On the Air" in h and mornin.SPOTIFY in h and "lands at 8 AM ET" in h and "lock-call-2026-12-11.mp3" in h
    assert "ON THE AIR: The Lock Call: Friday, December 11 (3:30)" in t and mornin.SPOTIFY in t
    d["pod"]["today"] = True
    assert "Today's show" in mornin.html_body(d) and "lands at 8 AM" not in mornin.text(d)
    assert "On the Air" not in mornin.html_body(_data())


def test_pod_picks_the_newest_show_up_to_the_day():
    from datetime import date
    p = mornin.pod(date(2026, 12, 11))
    assert p and p["title"].endswith("December 11") and not p["title"].startswith("JuiceBox Bi-Daily") and p["length"] == "3:30"
    assert mornin.pod(date(2026, 11, 1)) is None
