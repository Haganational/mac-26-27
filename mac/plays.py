"""Three Plays: the morning email of the model's three biggest leans, each at the best legal-in-Ohio number.

Matthew, Dec 8 2026: "email me the best 3 plays each morning at 8am and the best book for each play."

How a play is picked (fixed rules, so yesterday's card can be rebuilt and graded honestly):
- Tonight's board is mac.tops.board(): every game on our 27 schedules with a pre-game model line and market line.
- For each game we read the latest line snapshot from every book (data/**/lines), as of the send time.
- A side's edge = how far the best available number on that side sits from the model's number. Totals the same.
- Books more than 3 points (spread) or 6 points (total) off the median are treated as stale and skipped.
- Gaps past tops.MAX_GAP are data problems, not leans; neutral-site games where the model and market disagree
  on the favorite are skipped (the feed can't tell us who is "home").
- One play per game; the three biggest edges win. Best book = best number, then best price.

Honesty: our model has never beaten the closing line (memory model-vs-books, biggest-edge-study: the nightly
top three went 204-219 on clean lines). These are model leans, and the email says so.

  python -m mac.plays                      # today's card (Eastern), as of now: writes out/plays/<day>.{html,txt,json}
  python -m mac.plays --day 2026-12-08 --at 13:00   # rebuild a card as of 13:00 UTC that day
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import date as Date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

from . import tops
from .leagues import ALL, ROOT

ET = tops.ET
SEND_HOUR = 8  # 8 AM Eastern
# Books Matthew can actually bet in Ohio. Pinnacle is shown as the sharp reference only.
LEGAL = {
    "draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "espnbet": "theScore Bet",
    "betrivers": "BetRivers", "hardrockbet": "Hard Rock Bet", "williamhill_us": "Caesars", "fanatics": "Fanatics",
}
SHARP = "pinnacle"
STALE = {"spread": 3.0, "total": 6.0}
MIN_EDGE = 0.5
N_PLAYS = 3
SITE = "https://hardwoodbricks.com"


# ---------------------------------------------------------------- lines


def _line_files(day: str) -> list[Path]:
    d0 = Date.fromisoformat(day)
    names = {(d0 + timedelta(days=k)).isoformat() + ".jsonl" for k in (-1, 0, 1)}
    seen: set[Path] = set()
    out = []
    for lg in ALL.values():
        d = lg.data_dir / "lines"
        for n in names:
            p = (d / n).resolve()
            if p.exists() and p not in seen:
                seen.add(p)
                out.append(p)
    return out


def latest_lines(day: str, now: datetime) -> dict[str, dict[str, Any]]:
    """odds event -> {tip, home, away, keys, books: {book: {spread: {team: (pt, price)}, total: {Over|Under: (pt, price)}}}}
    using each book's newest capture at or before `now`."""
    stamp = now.astimezone(timezone.utc).isoformat(timespec="seconds")[:19]
    events: dict[str, dict[str, Any]] = {}
    newest: dict[tuple[str, str], str] = {}
    rows = []
    for p in _line_files(day):
        with p.open() as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("captured_at", "")[:19] > stamp or r.get("market") not in ("spreads", "totals"):
                    continue
                if r.get("commence_time", "")[:19] <= r["captured_at"][:19]:  # in-game number
                    continue
                rows.append(r)
                k = (r["odds_event_id"], r["book"])
                if r["captured_at"] > newest.get(k, ""):
                    newest[k] = r["captured_at"]
    for r in rows:
        ev, bk = r["odds_event_id"], r["book"]
        if r["captured_at"] != newest[(ev, bk)] or r.get("point") is None:
            continue
        e = events.setdefault(ev, {"tip": r["commence_time"], "home": r["home_team"], "away": r["away_team"],
                                   "keys": set(), "books": {}})
        for side, key in ((r["home_team"], r.get("home_key")), (r["away_team"], r.get("away_key"))):
            if key:
                e["keys"].add((side, key))
        m = "spread" if r["market"] == "spreads" else "total"
        e["books"].setdefault(bk, {"spread": {}, "total": {}})[m][r["outcome"]] = (float(r["point"]), r.get("price"))
    return events


def _odds_name(e: dict[str, Any], team_key: str, other_key: str) -> str | None:
    """The odds feed's name for our team, from either side's key."""
    names = {k: n for n, k in e["keys"]}
    if team_key in names:
        return names[team_key]
    if other_key in names:
        return e["away"] if names[other_key] == e["home"] else e["home"]
    return None


def match_event(b: dict[str, Any], events: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    tip = tops._iso(b["tip"])
    want = {b["home"]["key"], b["away"]["key"]} - {None}
    best = None
    for e in events.values():
        if not want & {k for _, k in e["keys"]}:
            continue
        gap = abs((tops._iso(e["tip"]) - tip).total_seconds())
        if gap <= 3 * 3600 and (best is None or gap < best[0]):
            best = (gap, e)
    return best[1] if best else None


# ---------------------------------------------------------------- picking


def _price(p: Any) -> int:
    return int(p) if p is not None else -110


def _fmt_price(p: Any) -> str:
    return "" if p is None else f"{int(p):+d}"


def _offers(e: dict[str, Any], market: str, outcome: str) -> list[tuple[str, float, Any]]:
    """[(book, point, price)] for one outcome, stale books dropped."""
    raw = [(bk, *v[market][outcome]) for bk, v in e["books"].items() if outcome in v[market]]
    if len(raw) >= 3:
        mid = median(pt for _, pt, _ in raw)
        raw = [o for o in raw if abs(o[1] - mid) <= STALE[market]]
    return raw


def _best(offers: list[tuple[str, float, Any]], higher: bool) -> tuple[float, int, list[str]] | None:
    """Best legal number (higher or lower is better), then best price; every book tied on both."""
    legal = [o for o in offers if o[0] in LEGAL]
    if not legal:
        return None
    pt = max(o[1] for o in legal) if higher else min(o[1] for o in legal)
    at = [o for o in legal if o[1] == pt]
    pr = max(_price(o[2]) for o in at)
    return pt, pr, sorted(LEGAL[o[0]] for o in at if _price(o[2]) == pr)


def candidates(b: dict[str, Any], e: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    matchup = tops._matchup(b)
    if b["sides_ok"]:
        for side, other in (("home", "away"), ("away", "home")):
            t = b[side]
            name = _odds_name(e, t["key"], b[other]["key"])
            if not name:
                continue
            best = _best(_offers(e, "spread", name), higher=True)
            if not best:
                continue
            pt, pr, books = best
            model = b["model_spread"] if side == "home" else -b["model_spread"]  # model's number on this side
            sharp = e["books"].get(SHARP, {}).get("spread", {}).get(name)
            out.append({"kind": "side", "game": b["id"], "tip": b["tip"], "matchup": matchup, "side": side,
                        "team": t["name"], "line": pt, "price": pr, "books": books, "model": round(model, 1),
                        "edge": round(pt - model, 1), "sharp": sharp[0] if sharp else None,
                        "label": f"{t['name']} {tops._num(pt)}"})
    if b["totals_ok"]:
        for way, higher in (("Over", False), ("Under", True)):
            best = _best(_offers(e, "total", way), higher=higher)
            if not best:
                continue
            pt, pr, books = best
            mt = b["model_total"]
            sharp = e["books"].get(SHARP, {}).get("total", {}).get(way)
            out.append({"kind": "total", "game": b["id"], "tip": b["tip"], "matchup": matchup, "side": way.lower(),
                        "line": pt, "price": pr, "books": books, "model": round(mt, 1),
                        "edge": round((mt - pt) if way == "Over" else (pt - mt), 1),
                        "sharp": sharp[0] if sharp else None, "label": f"{way} {pt:g}"})
    return out


def card(day: str, now: datetime, board: list[dict[str, Any]] | None = None,
         events: dict[str, dict[str, Any]] | None = None, replay: bool = False) -> dict[str, Any]:
    bd = board if board is not None else tops.board(day, now, replay=replay)
    ev = events if events is not None else latest_lines(day, now)
    pool = []
    for b in bd:
        e = match_event(b, ev)
        if e:
            pool += [c for c in candidates(b, e) if c["edge"] >= MIN_EDGE and c["edge"] <= tops.MAX_GAP]
    pool.sort(key=lambda c: (-c["edge"], c["tip"], c["game"], c["kind"]))
    plays, used = [], set()
    for c in pool:
        if c["game"] in used:
            continue
        used.add(c["game"])
        plays.append(c)
        if len(plays) == N_PLAYS:
            break
    return {"day": day, "as_of": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
            "games": len(bd), "priced": len({c["game"] for c in pool}), "plays": plays}


def send_time(day: str) -> datetime:
    return datetime.combine(Date.fromisoformat(day), time(SEND_HOUR), ET)


def grade(c: dict[str, Any], scores: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    scores = scores if scores is not None else tops.final_scores()
    for p in c["plays"]:
        p["result"] = tops.grade_pick(p, scores.get(p["game"]))
        sc = scores.get(p["game"]) or {}
        if sc.get("status") == "final":
            p["final"] = f"{sc['away']:g}-{sc['home']:g}"
    return c


def record(plays: list[dict[str, Any]]) -> str:
    w = sum(p.get("result") == "win" for p in plays)
    l = sum(p.get("result") == "loss" for p in plays)
    pu = sum(p.get("result") == "push" for p in plays)
    return f"{w}-{l}" + (f"-{pu}" if pu else "")


# ---------------------------------------------------------------- the email


def _tip_et(v: str) -> str:
    t = tops._iso(v).astimezone(ET)
    return t.strftime("%-I:%M %p").replace(":00 ", " ") + " ET"


def _why(p: dict[str, Any]) -> str:
    if p["kind"] == "side":
        m = p["model"]
        mine = f"{p['team']} {tops._num(m)}" if m else "a pick'em"
        return f"Model makes it {mine}. Best number out there is {tops._num(p['line'])}, {_a(p['edge'])} {p['edge']:g}-point gap."
    return f"Model total {p['model']:g}. Best {p['side']} number is {p['line']:g}, {p['edge']:g} points of daylight."


def _a(x: float) -> str:
    return "an" if str(f"{x:g}").startswith(("8", "11", "18")) else "a"


def _sharp(p: dict[str, Any]) -> str:
    if p["sharp"] is None:
        return ""
    s = tops._num(p["sharp"]) if p["kind"] == "side" else f"{p['sharp']:g}"
    return f"Pinnacle (sharp reference): {s}"


def _yline(y: dict[str, Any] | None) -> str:
    if not y or not y["plays"]:
        return ""
    done = [p for p in y["plays"] if p.get("result") in ("win", "loss", "push")]
    if not done:
        return ""
    bits = []
    for p in y["plays"]:
        r = {"win": "W", "loss": "L", "push": "P", "void": "off"}.get(p.get("result") or "", "pending")
        bits.append(f"{p['label']} ({r})")
    return f"Yesterday went {record(y['plays'])}: " + ", ".join(bits) + "."


def text(c: dict[str, Any], y: dict[str, Any] | None = None) -> str:
    d = Date.fromisoformat(c["day"])
    lines = [f"THREE PLAYS | {d.strftime('%A, %B %-d')}", "Hardwood Bricks. Keep it mid. Keep it real.", ""]
    if not c["plays"]:
        lines += ["Nothing on tonight's board clears the bar. Keep your money in your pocket today.", ""]
    for i, p in enumerate(c["plays"], 1):
        lines += [f"{i}. {p['label']} ({_fmt_price(p['price'])})",
                  f"   Best book: {', '.join(p['books'])}",
                  f"   {p['matchup']}, {_tip_et(p['tip'])}",
                  f"   {_why(p)}"]
        if _sharp(p):
            lines.append(f"   {_sharp(p)}")
        lines.append("")
    yl = _yline(y)
    if yl:
        lines += [yl, ""]
    lines += ["Model leans, not locks. Our model has never beaten the closing number over a full season, and the biggest "
              "nightly gaps have gone about 49% on clean lines. Bet with your head, or not at all.",
              f"Lines as of {_asof(c)}. Books: Ohio-legal only. Odds move; check before you click.",
              f"{SITE}"]
    return "\n".join(lines)


def _asof(c: dict[str, Any]) -> str:
    return tops._iso(c["as_of"]).astimezone(ET).strftime("%-I:%M %p ET")


BRICK, WALNUT, PAPER, INK = "#8c2311", "#33200f", "#f4efe4", "#1a1410"
SERIF = "'Zilla Slab',Georgia,'Times New Roman',serif"
SANS = "'Sofia Sans',Arial,Helvetica,sans-serif"


def html_body(c: dict[str, Any], y: dict[str, Any] | None = None) -> str:
    e = html.escape
    d = Date.fromisoformat(c["day"])
    rows = []
    if not c["plays"]:
        rows.append(f'<tr><td style="padding:18px 24px;font:16px/1.5 {SERIF};color:{INK}">Nothing on tonight\'s board '
                    f'clears the bar. Keep your money in your pocket today.</td></tr>')
    for i, p in enumerate(c["plays"], 1):
        sharp = _sharp(p)
        rows.append(
            f'<tr><td style="padding:16px 24px;border-top:1px solid #d9cfbd">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td width="44" valign="top" style="font:700 34px/1 {SERIF};color:{BRICK}">{i}</td>'
            f'<td valign="top">'
            f'<div style="font:700 21px/1.25 {SERIF};color:{INK}">{e(p["label"])} '
            f'<span style="font:600 15px {SANS};color:{WALNUT}">{e(_fmt_price(p["price"]))}</span></div>'
            f'<div style="font:700 13px/1.6 {SANS};color:{BRICK};letter-spacing:.06em;text-transform:uppercase">'
            f'Best book: {e(", ".join(p["books"]))}</div>'
            f'<div style="font:14px/1.5 {SANS};color:{WALNUT}">{e(p["matchup"])} &middot; {e(_tip_et(p["tip"]))}</div>'
            f'<div style="font:15px/1.5 {SERIF};color:{INK};padding-top:4px">{e(_why(p))}</div>'
            + (f'<div style="font:12px/1.5 {SANS};color:#7a6a55">{e(sharp)}</div>' if sharp else "")
            + '</td></tr></table></td></tr>')
    yl = _yline(y)
    if yl:
        rows.append(f'<tr><td style="padding:12px 24px;border-top:1px solid #d9cfbd;font:14px/1.5 {SANS};color:{WALNUT}">'
                    f'{e(yl)}</td></tr>')
    return f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER}"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#fbf8f1">
<tr><td style="padding:22px 24px 14px;border-bottom:4px double {WALNUT}">
<div style="font:800 34px/1 {SERIF};letter-spacing:.02em"><span style="color:{BRICK}">THREE</span> <span style="color:{WALNUT}">PLAYS</span></div>
<div style="font:600 12px/1.8 {SANS};color:{WALNUT};letter-spacing:.12em;text-transform:uppercase">
{e(d.strftime('%A, %B %-d, %Y'))} &middot; Hardwood Bricks &middot; Keep it mid. Keep it real.</div></td></tr>
{''.join(rows)}
<tr><td style="padding:14px 24px 22px;border-top:4px double {WALNUT};font:12px/1.55 {SANS};color:#7a6a55">
<b style="color:{BRICK}">Model leans, not locks.</b> Our model has never beaten the closing number over a full season, and
the biggest nightly gaps have gone about 49% on clean lines. Bet with your head, or not at all.<br>
Lines as of {e(_asof(c))}. Ohio-legal books only. Odds move; check before you click. Best book = best number, then best price.<br>
<a href="{SITE}" style="color:{BRICK}">hardwoodbricks.com</a></td></tr>
</table></td></tr></table></body></html>"""


def subject(c: dict[str, Any]) -> str:
    d = Date.fromisoformat(c["day"])
    if not c["plays"]:
        return f"Three Plays, {d.strftime('%b %-d')}: nothing worth it today"
    top = c["plays"][0]
    return f"Three Plays, {d.strftime('%b %-d')}: {top['label']} leads"


def build(day: str, now: datetime, out: Path) -> dict[str, Any]:
    c = card(day, now)
    yday = (Date.fromisoformat(day) - timedelta(days=1)).isoformat()
    y = grade(card(yday, send_time(yday), replay=True))
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{day}.txt").write_text(text(c, y))
    (out / f"{day}.html").write_text(html_body(c, y))
    meta = {**c, "subject": subject(c), "yesterday": y}
    (out / f"{day}.json").write_text(json.dumps(meta, indent=1, default=list))
    return meta


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", help="Eastern date, default today")
    ap.add_argument("--at", help="HH:MM UTC on --day to rebuild as of; default now")
    ap.add_argument("--out", default=str(ROOT / "out" / "plays"))
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    day = a.day or now.astimezone(ET).date().isoformat()
    if a.at:
        h, m = map(int, a.at.split(":"))
        now = datetime.combine(Date.fromisoformat(day), time(h, m), timezone.utc)
    meta = build(day, now, Path(a.out))
    print(json.dumps({"subject": meta["subject"], "games": meta["games"], "priced": meta["priced"],
                      "plays": [p["label"] + " @ " + "/".join(p["books"]) for p in meta["plays"]],
                      "out": a.out}, indent=1))


if __name__ == "__main__":
    main()
