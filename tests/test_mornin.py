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


def test_front_rotation_puts_his_pin_then_the_issue_first():
    from datetime import datetime, timezone
    from mac import hub
    mm = {"title": "T", "dek": "D", "href": "morning/2026-12-11.html", "plate": "<div></div>", "no": 3}
    pin = {"label": "Article", "title": "P", "href": "articles/p.html", "league": "", "photo": "", "dek": "", "author": "",
           "until_ms": 0, "article": True}
    r = hub.front_rotation(pin, None, [], [], datetime(2026, 12, 11, 15, tzinfo=timezone.utc), mornin=mm)
    # Dec 19 2026: his pin ("above the fold") leads even over the morning issue; the issue is next.
    assert r[0]["href"] == "articles/p.html" and r[1]["href"] == "morning/2026-12-11.html" and r[1]["plate"]
    r = hub.front_rotation(None, None, [], [], datetime(2026, 12, 11, 15, tzinfo=timezone.utc), mornin=mm)
    assert r[0]["href"] == "morning/2026-12-11.html"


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


def test_email_and_record_use_the_pressed_card(tmp_path, monkeypatch):
    """One card a day: after press, the email reuses the frozen card, and yesterday is graded from the frozen one."""
    import json
    from datetime import date, datetime, timezone
    monkeypatch.setattr(mornin, "ISSUES", tmp_path)
    card = {"day": "2026-12-16", "as_of": "2026-12-16T12:52:00+00:00", "games": 1, "priced": 1,
            "plays": [{"kind": "total", "game": "g1", "side": "under", "line": 150.5, "label": "Under 150.5",
                       "matchup": "A at B", "result": "loss", "final": "1-2"}]}
    (tmp_path / "2026-12-16.json").write_text(json.dumps({"card": card}))
    assert mornin.pressed_card(date(2026, 12, 16))["plays"][0]["label"] == "Under 150.5"
    assert mornin.pressed_card(date(2026, 12, 15)) is None
    printed = mornin._printed(date(2026, 12, 16))
    assert printed["plays"][0]["label"] == "Under 150.5" and "result" not in printed["plays"][0]
    monkeypatch.setattr(mornin.plays, "card", lambda *a, **k: {"day": a[0], "as_of": "x", "plays": []})
    monkeypatch.setattr(mornin.tops, "final_scores", lambda: {})
    for name in ("ledger", "papers", "top_notes", "pod"):
        monkeypatch.setattr(mornin, name, lambda *a, **k: [])
    after = mornin.build_data("2026-12-16", datetime(2026, 12, 16, 14, 32, tzinfo=timezone.utc))
    assert after["card"]["as_of"] == "2026-12-16T12:52:00+00:00"
    at_press = mornin.build_data("2026-12-16", mornin.press_time(date(2026, 12, 16)))
    assert at_press["card"]["as_of"] == "x"


def test_wire_stories_stay_out_of_the_top(tmp_path, monkeypatch):
    """Dec 20 2026: 43 AAO wire stories ran as "From the Fieldhouse" bites above the plays. The top is Matthew's."""
    from datetime import date, datetime, timezone
    from mac import notes
    head = "---\n{}title: {}\nauthor: Matthew Hagan\nleague: mac\ndate: 2026-12-19\n---\n\nEastern gave Louisville all it could handle.\n"
    (tmp_path / "2026-12-19-habhab-1548.md").write_text(head.format("", "Habhab Has Game"), encoding="utf-8")
    (tmp_path / "2026-12-19-aao-the-navy-1040.md").write_text(head.format("kind: wire\n", "The Navy"), encoding="utf-8")
    monkeypatch.setattr(notes, "NOTES_DIR", tmp_path)
    top = mornin.top_notes(date(2026, 12, 20), datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc))
    assert [n["title"] for n in top] == ["Habhab Has Game"]
