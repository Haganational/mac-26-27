from datetime import datetime, timezone

from mac import plays


def _board(**kw):
    b = {"id": "g1", "tip": "2026-12-09T00:00Z", "neutral": False,
         "home": {"key": "ohio", "name": "Ohio"}, "away": {"key": "akron", "name": "Akron"},
         "spread": -3.0, "total": 140.0, "model_spread": -8.0, "model_total": 141.0,
         "sides_ok": True, "totals_ok": True}
    b.update(kw)
    return b


def _event(books):
    return {"ev1": {"tip": "2026-12-09T00:00:00Z", "home": "Ohio Bobcats", "away": "Akron Zips",
                    "keys": {("Ohio Bobcats", "ohio"), ("Akron Zips", "akron")}, "books": books}}


def _bk(home_pt, home_pr=-110, total=140.0):
    return {"spread": {"Ohio Bobcats": (home_pt, home_pr), "Akron Zips": (-home_pt, -110)},
            "total": {"Over": (total, -110), "Under": (total, -110)}}


NOW = datetime(2026, 12, 8, 13, tzinfo=timezone.utc)


def test_best_legal_book_wins_and_offshore_ignored():
    ev = _event({"draftkings": _bk(-3.0), "fanduel": _bk(-2.5, -115), "betmgm": _bk(-2.5, -105),
                 "bovada": _bk(-1.5), "pinnacle": _bk(-3.0)})
    c = plays.card("2026-12-08", NOW, board=[_board()], events=ev)
    p = c["plays"][0]
    assert p["label"] == "Ohio -2.5" and p["books"] == ["BetMGM"] and p["price"] == -105
    assert p["edge"] == 5.5 and p["sharp"] == -3.0


def test_stale_book_dropped_and_one_play_per_game():
    ev = _event({"draftkings": _bk(-3.0), "fanduel": _bk(-3.0), "betmgm": _bk(4.0)})
    c = plays.card("2026-12-08", NOW, board=[_board()], events=ev)
    assert len(c["plays"]) == 1 and c["plays"][0]["line"] == -3.0


def test_no_edge_no_play_and_email_says_so():
    ev = _event({"draftkings": _bk(-8.0, total=141.0)})
    c = plays.card("2026-12-08", NOW, board=[_board()], events=ev)
    assert c["plays"] == []
    assert "nothing worth it" in plays.subject(c)
    assert "Model leans, not locks" in plays.text(c) and "Model leans, not locks" in plays.html_body(c)


def test_grade_and_record():
    ev = _event({"draftkings": _bk(-3.0)})
    c = plays.card("2026-12-08", NOW, board=[_board()], events=ev)
    plays.grade(c, {"g1": {"status": "final", "home": 80.0, "away": 70.0}})
    assert c["plays"][0]["result"] == "win" and plays.record(c["plays"]) == "1-0"
