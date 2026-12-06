

def test_watch_line_says_tv_or_streaming_in_a_sentence():
    from mac import schedule_view as sv
    g = {"broadcasts": [{"name": "ESPN+", "market": "National"}, {"name": "CBSSN", "market": "National"}], "neutral_site": False,
         "et": {"day_label": "Sat, Dec 12", "time": "7 PM", "tba": False}, "date": "2026-12-13T00:00Z",
         "home": {"name": "Kent State Golden Flashes"}, "away": {"name": "UMass Minutemen"}, "venue": "MAC Center", "venue_city": "Kent", "venue_state": "OH"}
    line = sv.watch_line(g, "UMass", "Kent State")
    assert line == "UMass at Kent State is on TV on CBSSN and streams on ESPN+, Sat, Dec 12 at 7 PM ET."
    assert sv.watch_line({**g, "broadcasts": [{"name": "ESPN+"}]}, "UMass", "Kent State").startswith("UMass at Kent State is streaming live on ESPN+")
    assert sv.watch_line({**g, "broadcasts": []}, "UMass", "Kent State").startswith("No TV channel or live stream is listed yet")
    ld = sv.event_ld(g, "UMass", "Kent State", "https://x/games/1.html")
    assert ld["@type"] == "SportsEvent" and ld["location"]["name"] == "MAC Center" and ld["homeTeam"]["name"] == "Kent State Golden Flashes"
