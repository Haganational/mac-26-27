from mac import rotation


def sub(pid, out, per, clock, team="1", hs=0, as_=0):
    return {"type": {"text": "Substitution"}, "team": {"id": team}, "period": {"number": per}, "clock": {"displayValue": clock},
            "participants": [{"athlete": {"id": pid}}], "text": f"P{pid} subbing {'out' if out else 'in'} for X",
            "homeScore": hs, "awayScore": as_}


def test_elapsed():
    assert rotation.elapsed(1, "20:00") == 0
    assert rotation.elapsed(1, "15:55") == 245
    assert rotation.elapsed(2, "20:00") == 1200
    assert rotation.elapsed(3, "0:00") == 2700


def test_stints_bench_and_lineups():
    starters = ["a", "b", "c", "d", "e"]
    plays = [sub("a", True, 1, "10:00", hs=10, as_=6), sub("f", False, 1, "10:00", hs=10, as_=6),
             sub("f", True, 2, "20:00", hs=30, as_=30), sub("a", False, 2, "20:00", hs=30, as_=30),
             {"type": {"text": "End Game"}, "homeScore": 70, "awayScore": 60, "period": {"number": 2}, "clock": {"displayValue": "0:00"}}]
    r = rotation.team_rotation(plays, "1", starters, True, 2)
    assert r["bench"] == ["f"]
    assert r["stints"]["a"] == [[0, 600], [1200, 2400]]
    assert r["stints"]["f"] == [[600, 1200]]
    assert sum(e - s for s, e in r["stints"]["b"]) == 2400
    top = r["lineups"][0]
    assert top["five"] == sorted(starters) and top["sec"] == 1800 and top["pm"] == 4 + (10 - 0)
    # the other team sees no substitutions
    assert rotation.team_rotation(plays, "2", starters, False, 2) is None
