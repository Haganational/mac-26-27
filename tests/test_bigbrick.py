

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
