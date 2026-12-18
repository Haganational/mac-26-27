"""Ask the Crew spend watch (Dec 17 2026).

The crew's chat box (templates/static/crew.js) calls the `ask-crew` Supabase edge function
(supabase/functions/ask-crew), which runs Claude Haiku 5.5 and refuses new questions once a day's
spend reaches $3 (Matthew's cap). Matthew wants a word when a day passes $1:

    python -m mac.crewchat watch     # collect.yml; emails once per Eastern day over $1 (mac/alert.py)
    python -m mac.crewchat status    # print today's spend

Days already alerted are kept in data/crewchat/alerts.json (committed with the snapshot).
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from . import alert

API = "https://ljdgkreoqgrirrfaykor.supabase.co/functions/v1/ask-crew"
SENT = Path(__file__).resolve().parent.parent / "data" / "crewchat" / "alerts.json"


def status() -> dict:
    with urllib.request.urlopen(urllib.request.Request(API, headers={"User-Agent": "hb-crewchat"}), timeout=20) as r:
        return json.loads(r.read())


def due(st: dict, sent: list[str]) -> bool:
    return float(st.get("cost_usd") or 0) > float(st.get("alert_usd") or 1) and st.get("day") not in sent


def watch() -> None:
    try:
        st = status()
    except Exception as e:  # noqa: BLE001 - a watch must never fail the run
        print(f"crewchat: status unavailable ({e})")
        return
    sent = json.loads(SENT.read_text()) if SENT.exists() else []
    print(f"crewchat: {st.get('day')} ${float(st.get('cost_usd') or 0):.3f} over {st.get('calls')} calls (cap ${st.get('cap_usd')})")
    if not due(st, sent):
        return
    body = (f"Ask the Crew has spent ${float(st['cost_usd']):.2f} on Claude Haiku today ({st['day']}, Eastern), "
            f"over {st.get('calls')} answers. It stops answering at ${st.get('cap_usd')} and reopens at midnight Eastern.\n\n"
            "Questions and answers are logged in the Juicebox Supabase project, table crew_chat_log.")
    if alert.send(f"Ask the Crew passed $1 today (${float(st['cost_usd']):.2f})", body):
        SENT.parent.mkdir(parents=True, exist_ok=True)
        SENT.write_text(json.dumps((sent + [st["day"]])[-60:]) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "watch":
        watch()
    else:
        print(json.dumps(status(), indent=2))
