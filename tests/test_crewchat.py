from mac import crewchat


def test_due_only_over_a_dollar_once_a_day():
    st = {"day": "2026-12-18", "cost_usd": 1.2, "alert_usd": 1}
    assert crewchat.due(st, [])
    assert not crewchat.due(st, ["2026-12-18"])
    assert not crewchat.due({**st, "cost_usd": 0.4}, [])
