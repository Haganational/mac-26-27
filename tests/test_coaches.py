from mac.leagues import ALL
from mac.players import load_coaches


def test_every_school_has_a_head_coach():
    coaches = load_coaches()
    keys = [t.key for lg in ALL.values() for t in lg.teams]
    missing = [k for k in keys if not (coaches.get(k) or {}).get("name")]
    assert not missing, missing
    assert all(c.get("source") for c in coaches.values())
