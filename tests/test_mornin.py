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
