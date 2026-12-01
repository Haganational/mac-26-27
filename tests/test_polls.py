from mac import polls as P
from mac.leagues import ALL


def _feed():
    unm = next(t for t in ALL["mw"].teams if t.key == "new-mexico")
    return {"rankings": [
        {"type": "ap", "headline": "AP Top 25 Week 5", "date": "2026-11-30T08:00Z",
         "ranks": [{"current": 2, "previous": 4, "points": 1400, "firstPlaceVotes": 3, "recordSummary": "7-1",
                    "team": {"id": unm.espn_id, "location": "New Mexico"}},
                   {"current": 1, "previous": 1, "points": 1497, "firstPlaceVotes": 58, "recordSummary": "8-0",
                    "team": {"id": "248", "location": "Houston"}}],
         "others": [{"points": 5, "team": {"id": "1", "location": "Small"}},
                    {"points": 111, "team": {"id": "156", "location": "Creighton"}}]},
        {"type": "usa", "headline": "Coaches Week 5", "date": "2026-11-30T08:00Z", "ranks": [], "others": []},
        {"type": "other", "ranks": []}]}


def test_parse_keeps_ap_and_coaches_and_maps_our_teams(tmp_path):
    snap = P.parse(_feed())
    assert snap["date"] == "2026-11-30" and set(snap["polls"]) == {"ap", "usa"}
    ap = snap["polls"]["ap"]
    assert [r["school"] for r in ap["ranked"]] == ["Houston", "New Mexico"]
    assert ap["ranked"][1]["key"] == "new-mexico" and ap["ranked"][1]["previous"] == 4
    assert [r["school"] for r in ap["others"]] == ["Creighton", "Small"], "vote-getters sorted by points"
    assert P.ranks(snap, "ap") == {"new-mexico": {"rank": 2, "points": 1400}}
    msg = P.save(snap, folder=tmp_path / "polls", latest=tmp_path / "polls.json")
    assert "new week" in msg and (tmp_path / "polls" / "2026-11-30.json").exists()
    assert "new week" not in P.save(snap, folder=tmp_path / "polls", latest=tmp_path / "polls.json")


def test_empty_feed_keeps_the_old_file(tmp_path):
    assert "kept the old file" in P.save(P.parse({"rankings": []}), folder=tmp_path, latest=tmp_path / "x.json")
    assert not (tmp_path / "x.json").exists()
