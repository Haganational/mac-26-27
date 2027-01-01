"""Render the static dashboard into site/: index.html plus one page per team."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import report, page3, shakedown, themove, bigmid, frontscore, tops, weekly, highlights, hub, nba_alumni, power, prep, preview_story, dailygamer, access, analysis, gamer, local, model, moments, press, player_pages, model_view, news, notes, oddsboard, ou_study, players, schedule_view, site_chrome, towns, travel, viz
from .config import BY_KEY, DATA_DIR, HOME, SEARCH, SITE_BASE, HOME_PATH, LEAGUE, LEAGUES, SEASON_LABEL, SHARED_DIR, SITE_DIR, SITE_NOINDEX, SITE_URL, TEAMS, TEMPLATES_DIR
from .espn import load_schedule
from .odds import load_all_rows
from .rosters import load_boxscores, load_rosters


def _editor_email() -> str:
    for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json"):
        if p.exists():
            return json.loads(p.read_text()).get("email") or "press@hardwoodbricks.com"
    return "press@hardwoodbricks.com"


def _editor_name() -> str:
    for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json"):
        if p.exists():
            return json.loads(p.read_text()).get("editor") or ""
    return ""


def bylines() -> dict[str, dict[str, Any]]:
    """Masthead staff and contributors keyed by the byline they file under (desk.html?by=<name>)."""
    for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json"):
        if p.exists():
            return {s["name"]: s for s in hub.staff(json.loads(p.read_text()))}
    return {}


def edition_editor() -> dict[str, Any] | None:
    """This edition's conference editor from the masthead (conference_editors), with their staff entry.

    No named editor means none is featured. The editor in chief editing their own edition also gets
    their masthead title ("MAC editor · Editor and publisher").
    """
    for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json"):
        if p.exists():
            mh = json.loads(p.read_text())
            break
    else:
        return None
    name = ((mh.get("conference_editors") or {}).get(LEAGUE.key) or "").strip()
    if not name:
        return None
    who = dict(bylines().get(name) or {"name": name, "slug": hub._slug(name)})
    role = f"{LEAGUE.short} editor"
    if name == mh.get("editor") and mh.get("editor_title"):
        role += f" · {mh['editor_title']}"
    who["role"] = role
    return who


def espn_lines_by_game() -> dict[str, dict[str, Any]]:
    """DraftKings line ESPN carried for finished games, keyed by ESPN game id."""
    return {b["game_id"]: b["espn_line"] for b in load_boxscores() if b.get("espn_line")}


def poll_rank_by_key() -> dict[str, int]:
    league = players.load_league_research()
    by_short = {t.short: t.key for t in TEAMS}
    out: dict[str, int] = {}
    for row in league.get("preseason_poll", []) or []:
        key = by_short.get(row.get("team", ""))
        if key and row.get("rank"):
            out[key] = row["rank"]
    return out


TWO_WORD_MASCOTS = ("Nittany Lions", "Fighting Camels", "Golden Flashes", "Blue Devils", "Tar Heels", "Red Storm", "Fighting Irish",
                    "Golden Eagles", "Mean Green", "Crimson Tide", "Fighting Muskies", "Golden Griffins", "Blue Raiders", "Red Raiders",
                    "Yellow Jackets", "Sun Devils", "Horned Frogs", "Demon Deacons", "Fighting Illini", "Rainbow Warriors", "Great Danes",
                    "Black Bears", "Purple Eagles", "Golden Hurricane", "Golden Gophers", "Scarlet Knights", "Red Wolves", "Thundering Herd",
                    "Golden Bears", "Mountain Hawks", "Big Green", "Big Red", "Green Wave", "Blue Hens", "Golden Lions", "Delta Devils",
                    "Purple Aces", "Golden Grizzlies", "Golden Panthers", "Blue Hose", "Fighting Hawks", "Red Flash", "Running Rebels",
                    "Fighting Scots", "Golden Rams", "Golden Hawks", "Fighting Quakers", "Red Foxes", "Black Knights", "Lady Lions",
                    "Blue Demons", "Runnin' Bulldogs", "Ragin' Cajuns", "Wolf Pack", "Screaming Eagles", "River Hawks")


def home_photo() -> dict[str, Any] | None:
    """The conference's home-city photo (mac.covers, the one tagged with this league) for the front's nameplate."""
    from . import covers
    return next(({**p, "src": f"static/covers/{p['file']}"} for p in covers.load().values() if p.get("league") == LEAGUE.key), None)


def school(name: str) -> str:
    """ "Cleveland State Vikings" -> "Cleveland State": the team name without its mascot."""
    for m in TWO_WORD_MASCOTS:
        if name.endswith(" " + m):
            return name[: -len(m) - 1]
    return name.rsplit(" ", 1)[0] if " " in name else name


def mac_ats(g: dict[str, Any]) -> list[dict[str, Any]]:
    """ATS result from each MAC team's side of a finished game: y (covered), n, push, or None (no line)."""
    out = []
    for side in ("home", "away"):
        key = g[side].get("key")
        if not key:
            continue
        cov = g.get("ats_cover")
        res = None if not cov else ("push" if cov == "push" else ("y" if cov == side else "n"))
        out.append({"key": key, "abbr": g[side]["abbr"], "res": res})
    return out


def ats_board(recent: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Against-the-spread records over the results window, MAC teams only, best first."""
    rec: dict[str, dict[str, Any]] = {t.key: {"key": t.key, "team": t.short, "abbr": t.abbr, "w": 0, "l": 0, "p": 0} for t in TEAMS}
    for g in recent:
        for m in g.get("mac_ats", []):
            if m["res"] in ("y", "n", "push"):
                rec[m["key"]]["wlp"[("y", "n", "push").index(m["res"])]] += 1
    rows = [r for r in rec.values() if r["w"] + r["l"] + r["p"]]
    rows.sort(key=lambda r: (-(r["w"] - r["l"]), -r["w"], r["team"]))
    return rows


def player_ranks(pls: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Player ratings by ESPN id, with MAC ranks for net (rk), offense and defense."""
    out = {pl["id"]: dict(pl) for pl in pls}
    for key, rk in (("off", "off_rk"), ("def", "def_rk")):
        for i, pl in enumerate(sorted(out.values(), key=lambda x: -(x.get(key) or 0)), 1):
            pl[rk] = i
    return out


def feature_model(data: dict[str, Any], prate: dict[str, dict[str, Any]]) -> None:
    """Color-coded model view and players to watch on every upcoming game, plus Home's model board."""
    for g in data["upcoming"]:
        g["mv"] = model_view.view(g.get("model"))
        g["ptw"] = model_view.players_to_watch([g["home"].get("key"), g["away"].get("key")], prate, len(prate))
    board = [g for g in data["upcoming"] if g.get("mv") and (g["mv"]["side"] or g["mv"]["ou"])]
    data["model_board"] = sorted(board, key=lambda g: -g["mv"]["max_gap"])


def tonight_games(upcoming: list[dict[str, Any]], now: datetime, hours: int = 36,
                  recent: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Games tipping in the next `hours` (or the next game day, if none fall inside it), games in
    progress, and tonight's finals, so a game stays on the strip from tip to final score."""
    soon = [g for g in upcoming if g.get("tip") and datetime.fromisoformat(g["tip"]) - now <= timedelta(hours=hours)]
    if not soon and upcoming:
        first = upcoming[0]["et"]["day_key"]
        soon = [g for g in upcoming if g["et"]["day_key"] == first]
    # Finals from the last 12 hours (tonight's slate, or last night's late games before morning).
    finals = [schedule_view.decorate(dict(g)) for g in (recent or [])
              if now - datetime.fromisoformat(g["date"].replace("Z", "+00:00")) <= timedelta(hours=12)]
    if soon or finals:
        return sorted(finals, key=lambda g: g["date"]) + soon
    return soon


def _with_projection(rows: list[dict[str, Any]], games: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add the 10,000-run league projection (mac.confsim) to each standings row: proj record, title and top-4 odds."""
    from . import atlarge, confsim
    try:
        ratings = atlarge.load_ratings()
        sim = confsim.simulate([t.key for t in TEAMS], games, ratings) if ratings else {}
    except Exception as e:  # noqa: BLE001 - the standings still render without odds
        print(f"projection: skipped ({e})")
        sim = {}
    for r in rows:
        p = sim.get(r["key"])
        if p and p["games_left"]:
            r["proj"] = f"{p['proj_w']}-{p['proj_l']}"
            r["title"], r["top4"] = confsim.pct(p["title"]), confsim.pct(p["top4"])
    return rows


def dashboard_data(now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    schedule = load_schedule()
    games = schedule["games"]
    line_rows = load_all_rows()
    history = analysis.line_history(line_rows)
    espn_lines = espn_lines_by_game()
    recent = analysis.recent_results(games, history, now)
    for g in recent:  # fall back to ESPN's DraftKings number when we have no snapshot
        if g["closing_spread"] is None and g["game_id"] in espn_lines:
            g["closing_spread"] = espn_lines[g["game_id"]]["home_spread"]
            g["closing_source"] = "espn"
            if g["closing_spread"] is not None:
                diff = g["margin"] + g["closing_spread"]
                g["ats_cover"] = "push" if diff == 0 else ("home" if diff > 0 else "away")
    for g in recent:
        g["mac_ats"] = mac_ats(g)
        g["md"] = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(schedule_view.ET).strftime("%b %-d")
    upcoming = [schedule_view.decorate(g) for g in analysis.upcoming(games, history, now)]
    window_days = schedule_view.group_by_day(upcoming, start=now, days=8)
    for day in window_days:
        day["lanes"] = schedule_view.assign_lanes(day["games"])
    hours = [g["et"]["hour"] for g in upcoming if g["et"]["hour"] is not None]
    lo = min([11] + [int(h) for h in hours])
    hi = max([23] + [int(h) + 1 for h in hours])
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_et": now.astimezone(schedule_view.ET).strftime("%a %b %-d, %-I:%M %p ET"),
        "schedule_fetched_at": schedule.get("fetched_at"),
        "season": SEASON_LABEL,
        "teams": [t.__dict__ for t in TEAMS],
        "espn_ids": {t.key: t.espn_id for t in TEAMS},
        "poll_rank": poll_rank_by_key(),
        "league": players.load_league_research(),
        "standings": _with_projection(analysis.standings(games), games),
        "upcoming": upcoming,
        "days": window_days,
        "hour_range": list(range(lo, hi)),
        "recent": recent,
        "ats": ats_board(recent),
        "posting": {**analysis.posting_stats(history), "by_book": [{**b, "name": oddsboard.book_name(b["book"])} for b in analysis.book_posting(line_rows)]},
        "history": list(history.values()),
        "counts": {
            "games": len(games),
            "completed": sum(1 for g in games if g["completed"]),
            "events_with_lines": len(history),
            "snapshots": sum(len(h["snapshots"]) for h in history.values()),
        },
    }


def team_games(team_key: str, games: list[dict[str, Any]], history: dict[str, dict[str, Any]], espn_lines: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    mapping = analysis.match_lines_to_games(games, history)
    out = []
    for g in games:
        if team_key not in (g["home"]["key"], g["away"]["key"]):
            continue
        is_home = g["home"]["key"] == team_key
        own, opp = (g["home"], g["away"]) if is_home else (g["away"], g["home"])
        home_spread = None
        ev = history.get(mapping.get(g["game_id"], ""))
        if ev and ev["latest"]["spread"] is not None:
            home_spread = ev["latest"]["spread"]
        elif g["game_id"] in espn_lines:
            home_spread = espn_lines[g["game_id"]]["home_spread"]
        team_spread = home_spread if is_home else (-home_spread if home_spread is not None else None)
        ats = None
        if g["completed"] and team_spread is not None and own["score"] is not None:
            diff = (own["score"] - opp["score"]) + team_spread
            ats = "push" if diff == 0 else ("cover" if diff > 0 else "miss")
        out.append({
            **g,
            "is_home": is_home,
            "opp_name": opp["name"],
            "opp_key": opp["key"],
            "own_score": own["score"],
            "opp_score": opp["score"],
            "won": (own["score"] or 0) > (opp["score"] or 0) if g["completed"] else None,
            "team_spread": team_spread,
            "ats": ats,
            "odds_event_id": ev["odds_event_id"] if ev else None,
        })
    return out


STAT_ROWS = [
    ("FG", "fieldGoalsMade-fieldGoalsAttempted"), ("FG%", "fieldGoalPct"),
    ("3PT", "threePointFieldGoalsMade-threePointFieldGoalsAttempted"), ("3P%", "threePointFieldGoalPct"),
    ("FT", "freeThrowsMade-freeThrowsAttempted"), ("FT%", "freeThrowPct"),
    ("Rebounds", "totalRebounds"), ("Offensive rebounds", "offensiveRebounds"), ("Defensive rebounds", "defensiveRebounds"),
    ("Assists", "assists"), ("Steals", "steals"), ("Blocks", "blocks"), ("Turnovers", "totalTurnovers"),
    ("Points off turnovers", "turnoverPoints"), ("Fast break points", "fastBreakPoints"), ("Points in paint", "pointsInPaint"),
    ("Fouls", "fouls"), ("Largest lead", "largestLead"),
]


def fmt_spread(v: float | None) -> str:
    return "–" if v is None else ("PK" if v == 0 else f"{v:+.1f}")


def _num(stats: dict[str, Any], key: str) -> float:
    try:
        return float(stats.get(key) or 0)
    except ValueError:
        return 0.0


def possessions(stats: dict[str, Any]) -> float:
    fga = _num({"x": (stats.get("fieldGoalsMade-fieldGoalsAttempted") or "0-0").split("-")[-1]}, "x")
    fta = _num({"x": (stats.get("freeThrowsMade-freeThrowsAttempted") or "0-0").split("-")[-1]}, "x")
    return fga - _num(stats, "offensiveRebounds") + _num(stats, "totalTurnovers") + 0.475 * fta


def game_page_context(g: dict[str, Any], box: dict[str, Any], snap: dict[str, Any] | None, ctx: dict) -> dict[str, Any]:
    sides = {}
    for side in ("home", "away"):
        t = g[side]
        tb = next((x for x in box["teams"] if str(x["espn_id"]) == str(t["espn_id"])), {"stats": {}})
        players_ = [p for p in box["players"] if str(p["team_espn_id"]) == str(t["espn_id"])]
        players_.sort(key=lambda p: (not p["starter"], p["dnp"], -(p.get("min") or 0)))
        poss = possessions(tb["stats"])
        sides[side] = {
            **t,
            "stats": tb["stats"],
            "players": players_,
            "poss": round(poss, 1) if poss else "–",
            "ortg": round(100 * (t["score"] or 0) / poss, 1) if poss else "–",
            "travel": ctx.get((g["game_id"], t["key"])) if t["key"] else None,
        }
    margin = (g["home"]["score"] or 0) - (g["away"]["score"] or 0)
    line = (box.get("espn_line") or {}).get("home_spread")
    if line is None and snap:
        line = snap["latest"]["spread"]
    total = (box.get("espn_line") or {}).get("total")
    if total is None and snap:
        total = snap["latest"]["total"]
    points = (g["home"]["score"] or 0) + (g["away"]["score"] or 0)
    ats = None
    if line is not None:
        diff = margin + line
        ats = "push" if diff == 0 else (f"{g['home']['abbr']} covered" if diff > 0 else f"{g['away']['abbr']} covered")
    total_res = None
    if total is not None:
        total_res = "push" if points == total else ("over" if points > total else "under")
    return {
        "g": g, "box": box, "snap": snap,
        "home": sides["home"], "away": sides["away"],
        "result": {"margin": margin, "ats": ats, "points": points, "total_res": total_res, "line": line, "total": total},
        "stat_rows": STAT_ROWS,
    }


def model_page_context(m: dict[str, Any]) -> dict[str, Any]:
    """Extra shapes the ratings page wants: scatter points and axis ranges, Eastern tip times."""
    pts = [(t["adj_o"], t["adj_d"], t["short"]) for t in m.get("all_teams", [])]
    if pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        lo_x, hi_x = 5 * int(min(xs) // 5), 5 * int(max(xs) // 5 + 1)
        lo_y, hi_y = 5 * int(min(ys) // 5), 5 * int(max(ys) // 5 + 1)
    else:
        lo_x, hi_x, lo_y, hi_y = 90, 125, 90, 125
    m["scatter"] = {
        "d1": [[round(p[0], 1), round(p[1], 1), p[2]] for p in pts],
        "x": [lo_x, hi_x], "y": [lo_y, hi_y],  # y runs low (good defense) at the top
        "xticks": list(range(lo_x, hi_x + 1, 5)), "yticks": list(range(lo_y, hi_y + 1, 5)),
    }
    for u in m["upcoming"]:
        e = schedule_view.et_fields(u)
        u["et"] = f"{e['weekday']} {e['md']} {e['time']}"
    return m

def follow_context() -> dict[str, Any]:
    """Team, coach, player and writer accounts to follow on X, from data/x_follow.json."""
    path = DATA_DIR / "x_follow.json"
    x = json.loads(path.read_text()) if path.exists() else {"teams": {}, "league": [], "league_media": []}
    teams, handles, with_handle, roster = [], set(), 0, 0
    for team in TEAMS:
        t = x["teams"].get(team.key, {"team_accounts": [], "coaches": [], "players": [], "media": [], "roster_url": ""})
        own = list(t["team_accounts"]) + [c["handle"] for c in t["coaches"]] + [p["handle"] for p in t["players"] if p.get("handle")]
        handles.update(h.lower() for h in own)
        with_handle += sum(1 for p in t["players"] if p.get("handle"))
        roster += len(t["players"])
        writers = [{"name": w, "outlet": m["name"]} for m in t.get("media", []) for w in m.get("writers", []) if w]
        teams.append({**t, "key": team.key, "short": team.short, "name": team.name, "espn_id": team.espn_id,
                      "n_handles": len(set(h.lower() for h in own)), "writers": writers})
    handles.update(a["handle"].lower() for a in x.get("league", []))
    return {"x": x, "teams": teams, "counts": {"handles": len(handles), "players": with_handle, "roster": roster}}


def _name_key(name: str) -> str:
    n = re.sub(r"[^a-z ]", "", (name or "").lower())
    return " ".join(w for w in n.split() if w not in ("jr", "sr", "ii", "iii", "iv"))


def attach_x_handles(profiles: dict[str, list[dict[str, Any]]]) -> None:
    """Copy each player's X handle from data/x_follow.json onto his profile (matched by name, then jersey)."""
    path = DATA_DIR / "x_follow.json"
    if not path.exists():
        return
    teams = json.loads(path.read_text()).get("teams", {})
    for key, plist in profiles.items():
        listed = [p for p in teams.get(key, {}).get("players", []) if p.get("handle")]
        by_name = {_name_key(p["name"]): p["handle"] for p in listed}
        by_jersey = {str(p.get("jersey")): p["handle"] for p in listed if p.get("jersey")}
        for p in plist:
            h = by_name.get(_name_key(p.get("name", "")))
            if not h and p.get("jersey") and str(p["jersey"]) in by_jersey:
                cand = next(x for x in listed if str(x.get("jersey")) == str(p["jersey"]))
                if _name_key(cand["name"]).split()[-1:] == _name_key(p.get("name", "")).split()[-1:]:
                    h = cand["handle"]
            if h:
                p["x_handle"] = h.lstrip("@")


def render_site() -> str:
    data = dashboard_data()
    now = datetime.fromisoformat(data["generated_at"])
    sched = load_schedule()["games"]
    game_teams = {g["game_id"]: [t for t in (g["home"].get("key"), g["away"].get("key")) if t] for g in sched}
    # Fieldhouse Notes: filed with games, teams, players and in the feed (MAC only for now).
    dispatches = notes.load(game_teams=game_teams) if LEAGUE.has("notes") else []
    # A story filed "about" one of this edition's team pages belongs on that team's page too (Dec 4 2026: the
    # Frank Martin article linked to UMass but UMass did not link back, so search had no path from team to story).
    own = {t["key"] for t in data["teams"]}
    for n in dispatches:
        m_ref = re.match(rf"/{re.escape(LEAGUE.path)}teams/([\w-]+)\.html", (n.get("ref") or {}).get("url") or "")
        if m_ref and m_ref.group(1) in own and m_ref.group(1) not in n["teams"]:
            n["teams"].append(m_ref.group(1))
    sched_by_id = {g["game_id"]: g for g in sched}
    for n in dispatches:  # the game line, early: the news sitemap's titles name the matchup (render_notes adds links)
        n["game"] = dispatch_game(sched_by_id.get(str(n.get("game_id") or "")), {})
    notes.copy_photos(dispatches, SITE_DIR)
    data["news"] = notes.merge_feed(news.view(now, limit=30), dispatches, now, limit=30)
    try:
        m = model.build_model(now, log=True)
    except Exception as exc:  # noqa: BLE001 - the rest of the site must still publish
        print(f"model: skipped ({exc!r})")
        m = None
    if m:
        proj = {u["game_id"]: u for u in m["upcoming"]}
        for g in data["upcoming"]:
            g["model"] = proj.get(g["game_id"])
        data["model_mac"] = {t["key"]: {k: t[k] for k in ("adj_o", "adj_d", "adj_em", "adj_t", "rk_adj_em", "sos", "net_pts")} for t in m["mac"]}
    prate = player_ranks((m.get("players") or {}).get("players") or []) if m else {}
    feature_model(data, prate)
    data["tonight"] = tonight_games(data["upcoming"], now, recent=data["recent"])
    data["live_count"] = sum(1 for g in data["upcoming"] if g.get("live"))
    data["book_names"] = {b: oddsboard.book_name(b) for h in data["history"] for b in h["latest_by_book"]}
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    env.globals["search"] = SEARCH
    env.globals["coaches"] = {t.key: players.team_context(t.key).get("coach") or {} for t in TEAMS}  # head coach line on team cards
    env.filters["book"] = oddsboard.book_name
    env.filters["school"] = school
    env.filters["nobreak"] = hub.nobreak  # "73-71" never splits at the hyphen in a headline
    env.filters["etday"] = lambda iso: (lambda t: f"{t:%a}, {t:%b} {t.day}, {t.year}")(schedule_view.to_et(iso)) if iso else ""
    env.globals["game_href"] = {}  # filled once box score and preview pages exist
    env.globals["league_key"] = LEAGUE.key  # livenotes.js: which edition's dispatches a page shows
    env.globals["site_up"] = "../" * LEAGUE.path.count("/")  # from an edition's root back to the site root (anchor pages live there)
    # Any D-I team we cover, by ESPN id, to its own edition's team page (from the site root), so a game page
    # links the opponent and its players even when they play in another conference.
    env.globals["xteam"] = {str(t.espn_id): f"{lg.path}teams/{t.key}.html" for lg in LEAGUES.values() for t in lg.teams}
    env.globals["xplayer"] = XPLAYER = all_player_pages()
    env.globals["bylines"] = bylines()  # masthead staff by name: a dispatch byline gets their face and a masthead link
    env.globals["edition_editor"] = edition_editor()  # the human editor featured on this edition's front page
    env.globals.update(site_url=SITE_URL, noindex=SITE_NOINDEX, season=SEASON_LABEL, brand=site_chrome.BRAND, site_name=site_chrome.SITE_NAME, floor=site_chrome.FLOOR, twitch=site_chrome.TWITCH_CHANNEL, youtube=site_chrome.YOUTUBE_CHANNEL, house_ad=site_chrome.AD, house_slips=site_chrome.HOUSE_SLIPS, tip=site_chrome.TIP, desk_pages=access.LOCKED_PAGES, asset_v=hashlib.sha1((TEMPLATES_DIR / 'static' / 'site.css').read_bytes() + (TEMPLATES_DIR / 'static' / 'nav.js').read_bytes() + (TEMPLATES_DIR / 'static' / 'specs.js').read_bytes() + (TEMPLATES_DIR / 'static' / 'tidy.css').read_bytes() + (TEMPLATES_DIR / 'static' / 'tidy.js').read_bytes() + (TEMPLATES_DIR / 'static' / 'crew.js').read_bytes()).hexdigest()[:8], notes_repo=notes.REPO, notes_kinds=notes.KINDS, notes_color=notes.COLOR,
                       nav_pages=site_chrome.PAGES, nav_teams=site_chrome.nav_teams(),
                       LG=LEAGUE.short, LG_name=LEAGUE.name, LG_region=LEAGUE.region, LG_key=LEAGUE.key, LG_tourney=LEAGUE.tournament,
                       n_teams=len(TEAMS), feat=LEAGUE.features, theme=LEAGUE.theme, art=f"backdrop-{LEAGUE.key}" if LEAGUE.key != "mac" else "backdrop",
                       leagues=league_links(), site_up="../" * LEAGUE.path.count("/"), home=HOME, front=HOME, home_path=HOME_PATH,
                       home_photo=home_photo())
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "teams").mkdir(exist_ok=True)

    flavor = gamer.load_flavor()
    on = str(data.get("generated_at") or "")[:10]
    index = env.get_template("index.html")
    # This conference's BricksIt magazine on its own front page (Matthew, Dec 6 2026: "Not being there at all is a big miss").
    try:
        from . import covers
        _iss = weekly.latest(LEAGUE.key)
        _pap = weekly.paper(LEAGUE.key)
        _cov = covers.pick(LEAGUE, _iss) if _iss else None
        env.globals["mag"] = {"paper": _pap, "issue": _iss, "cover": _cov,
                              "date": datetime.fromisoformat(_iss["date"]).strftime("%B %-d") if _iss else "",
                              "headline": ((_iss or {}).get("lead") or {}).get("headline", "")} if _pap else None
    except Exception as exc:  # noqa: BLE001  (the front page must build even if the magazine can't)
        print(f"mag: skipped ({exc})")
        env.globals["mag"] = None
    # The newsstand on every conference landing page (Matthew, Dec 12 2026: the vintage marquee plus the newsstand is
    # "our signature across conference landing pages"): this league's paper first, then the other papers.
    up = "../" * LEAGUE.path.count("/") if LEAGUE.path else ""
    rack = []
    for i, lg in enumerate(LEAGUES.values()):
        pap = weekly.paper(lg.key)
        if pap and lg.key != LEAGUE.key:
            rack.append({"short": lg.short, "href": f"{up}{lg.path + '/' if lg.path else ''}weekly.html", "paper": pap,
                         "cream": hub.cream(lg.key, pap.get("accent", ""), i)})
    env.globals["rack"] = rack
    scene = scene_setters(data.get("tonight") or [], flavor, on)
    window_rows = tops.window()  # The Window (Nov 21 2026): Tops and Bottoms picks by game, for Tonight cards and recaps
    house = tops.standings(tops.load_cards())  # the four cappers' ledger, for the front's Window corner
    write_front(index.render(d=data, data_json=json.dumps(data), scene=scene, window=window_rows, house=house))
    (SITE_DIR / "data.json").write_text(json.dumps(data))
    (SITE_DIR / ".nojekyll").write_text("")

    games = load_schedule()["games"]
    history = analysis.line_history(load_all_rows())
    espn_lines = espn_lines_by_game()
    profiles = players.build_profiles(games)
    phref = player_pages.hrefs(profiles)
    bios = {str(p["espn_id"]): {"hometown": p.get("hometown")} for plist in profiles.values() for p in plist}
    if LEAGUE.has("x"):
        attach_x_handles(profiles)
    standings = {r["key"]: r for r in data["standings"]}
    itins = travel.all_itineraries(games)
    ctx = travel.game_context(itins)
    mapping = analysis.match_lines_to_games(games, history)
    boxes = {b["game_id"]: b for b in load_boxscores()}
    teamlinks = [{"key": t.key, "short": t.short} for t in TEAMS]

    notes_by_game = notes.by_game(dispatches)
    notes_by_player = notes.by_player(dispatches)

    # Box score pages, one per finished game we have a box for.
    (SITE_DIR / "games").mkdir(exist_ok=True)
    game_tpl = env.get_template("game.html")
    by_id = {g["game_id"]: g for g in games}
    have_box = set()
    said = {str(x["id"]): x for x in (m or {}).get("season_to_date", [])}
    nba = (nba_alumni.load_nights(), nba_alumni.load_colleges())
    published = gamer.load_published()
    recap_changes = gamer.load_modified()
    clips = highlights.load()
    previews_saved = preview_story.load()
    built_at = datetime.fromisoformat(data["generated_at"])
    news_items = []  # (path, headline, published) for the news sitemap
    desk = []  # our own recaps and previews, for the front page's lead stories
    CANON.clear(); CANON.update(canon_games(games))
    from .today import school as _short
    short_names = {g[s_]["name"]: _short(g[s_]["name"], g[s_].get("key")) for g in games for s_ in ("home", "away")
                   if g.get(s_, {}).get("name")}
    env.globals["canon_game"] = CANON
    for gid, box in boxes.items():
        g = by_id.get(gid)
        if not g or not g["completed"]:
            continue
        snap = history.get(mapping.get(gid, ""))
        mp = model_view.past_view(said.get(gid))
        gc = game_page_context(g, box, snap, ctx)
        gc["moments"] = moments.shared().moments(gid, g["date"], gc["result"]["line"], gc["result"]["total"])
        gc["highs"] = moments.shared().highs() if gc["moments"] is not None else None
        gc["crowd_line"] = report.crowd_line(report.crowd(box.get("attendance"), g["home"].get("key"),
                                                          short_names.get(g["home"]["name"], g["home"]["name"]),
                                                          bool(g.get("neutral_site"))))
        gm = gamer.write(gc, mp, flavor, bios, nba=nba)
        rep = report.for_game(gc, games, short_names)  # the written game report, when there is one (Dec 6 2026)
        if rep:
            gm["headline"] = rep["headline"]
            gm["paragraphs"] = rep["paragraphs"] + [p_ for p_ in (gm.get("tail"), gm.get("nba_para")) if p_]
            gm["report"] = rep
        pre = previews_saved.get(gid)  # the preview we ran before tip, kept under the recap
        up = "../" + "../" * LEAGUE.path.count("/")
        links = {pl["name"]: ("../" + phref[pid] if pid in phref else up + XPLAYER[pid])
                 for side in ("home", "away") for pl in gc[side]["players"]
                 if (pid := str(pl.get("espn_id"))) in phref or pid in XPLAYER}
        gm["html"] = [gamer.linkify(t, links) for t in gm["paragraphs"]]
        gm["scoring_html"] = gamer.linkify(gm["scoring"], links)
        pub = gamer.stamp(published, gid, built_at, g["date"])
        game_photos = [ph for n in notes_by_game.get(gid, []) for ph in n.get("photos", [])]
        ld = gamer.json_ld(gc, gm, pub, gamer.changed(recap_changes, gid, gm, pub, built_at), site_chrome.SITE_NAME, photos=game_photos)
        win = tops.graded(window_rows.get(str(gid), []), g["home"].get("score"), g["away"].get("score"))
        html = game_tpl.render(window=win, d=data, teamlinks=teamlinks, fmt_spread=fmt_spread, game_notes=notes_by_game.get(gid, []),
                               mp=mp, gm=gm, pre=pre, published=pub, hl=highlights.for_game(gid, clips), phref=phref, lead_photo=(game_photos or [None])[0], ld_json=json.dumps(ld).replace("</", "<\\/"), **gc)
        (SITE_DIR / "games" / f"{gid}.html").write_text(html)
        # The pregame notes sheet is only built for upcoming games; once the game is final its address
        # went 404 in Search Console (Dec 11 2026). Leave a forward to the game page instead.
        (SITE_DIR / "games" / f"{gid}-notes.html").write_text(site_chrome.forward(f"{gid}.html"))
        # Same for the Daily Gamer prep kit (two were 404 in the live sitemap check, Dec 20 2026).
        (SITE_DIR / "games" / f"{gid}-gamer.html").write_text(site_chrome.forward(f"{gid}.html"))
        have_box.add(gid)
        desk.append({"href": f"games/{gid}.html", "title": gm["headline"], "kind": "recap", "published": pub,
                     "dek": (gm["paragraphs"] or [""])[0], "photo": (game_photos or [None])[0], "video": gid in clips})
        if gid not in CANON:
            news_items.append((f"games/{gid}.html", gm["headline"], pub))
    gamer.save_published(published)
    gamer.save_modified(recap_changes)

    # Where a game name links: its box score once played, otherwise its odds while a line is up.
    game_href = {g["game_id"]: f"odds.html#ev{g['line']['odds_event_id']}" for g in data["upcoming"]
                 if g.get("line") and g["line"].get("odds_event_id")}
    previews = [g for g in data["upcoming"] if g.get("mv") and g["game_id"] not in have_box]
    game_href.update({g["game_id"]: f"games/{g['game_id']}.html" for g in previews})  # preview page until it's played
    game_href.update({gid: f"games/{gid}.html" for gid in have_box})
    env.globals["game_href"] = game_href

    # TV schedule: every game, by week and day, Eastern time.
    season = [schedule_view.decorate(dict(g)) for g in games]
    for g in season:
        g["box"] = g["game_id"] in have_box

    # Odds screen: per-book prices, best number, open vs now, movement, model gaps.
    now = datetime.fromisoformat(data["generated_at"])
    line_rows = load_all_rows()
    odds_ctx = oddsboard.page_context(now, games, line_rows, mapping, oddsboard.load_projections(),
                                      decorate=schedule_view.decorate)
    odds_ctx["budget"] = oddsboard.budget(now, line_rows)
    (SITE_DIR / "odds.html").write_text(env.get_template("odds.html").render(
        d=data, o=odds_ctx, fmt_spread=fmt_spread, book_name=oddsboard.book_name))
    data["odds_summary"] = {"games": len(odds_ctx["board"]), "books": len(odds_ctx["books"]), "edges": odds_ctx["edges"],
                            "budget": odds_ctx["budget"]}
    data["best_play"] = odds_ctx["best_play"]

    # News ticker: the full feed, with team filter chips and feed health.
    full_news = notes.merge_feed(news.view(now, limit=400), dispatches, now)
    (SITE_DIR / "news.html").write_text(env.get_template("news.html").render(
        d=data, n=full_news, host=news.host))

    # Follow-on-X checklist.
    if LEAGUE.has("x"):
        (SITE_DIR / "follow.html").write_text(env.get_template("follow.html").render(d=data, **follow_context()))

    # About / masthead: who we are, coverage, cadence, standards (for readers and press offices).
    mh_path = next((p for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json") if p.exists()), DATA_DIR / "masthead.json")
    masthead = json.loads(mh_path.read_text()) if mh_path.exists() else {}
    (SITE_DIR / "about.html").write_text(env.get_template("about.html").render(d=data, mh=masthead))

    # MidMaxx60 was discontinued Nov 26, 2026 (Matthew). Old links (and MAC90's) land on the edition's home.
    ou = ou_study.build()
    for old in ("midmaxx60.html", "mac90.html"):
        (SITE_DIR / old).write_text(
            '<!doctype html><meta charset="utf-8"><title>Hardwood Bricks</title><link rel="canonical" href="index.html">'
            '<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url=index.html"><a href="index.html">Home</a>\n')

    # The Big Mid: this edition's week, for the weekly recap video (python -m mac.bigmid reads every edition's file).
    try:
        (SITE_DIR / "bigmid.json").write_text(json.dumps(bigmid.edition(now, data["recent"], data["upcoming"], boxes, data["standings"])))
    except Exception as exc:  # noqa: BLE001 - the site must still publish
        print(f"bigmid: skipped ({exc!r})")

    # Data Visualized: one posting clock per game.
    (SITE_DIR / "viz.html").write_text(env.get_template("viz.html").render(
        d=data, v=viz.page_context(analysis.posting_clocks(load_all_rows(), now)), ou=ou,
        ev_href={ev: h for gid, ev in mapping.items() if (h := game_href.get(gid, "")).startswith("games/")}))

    # The Move (Desk tab, Dec 2026): open-to-close line moves, Pinnacle vs retail, two paper trades.
    try:
        (SITE_DIR / "move.html").write_text(env.get_template("move.html").render(
            d=data, m=themove.page_context(load_all_rows(), games, mapping, now, LEAGUE, {t.key: t.short for t in TEAMS})))
    except Exception as exc:  # noqa: BLE001 - the site must still publish
        print(f"move: skipped ({exc!r})")

    # The Shakedown (Desk tab): ten seasons of home courts, ATS and totals from the CBBD study.
    (SITE_DIR / "shakedown.html").write_text(env.get_template("shakedown.html").render(
        d=data, s=shakedown.page_context(LEAGUE, list(LEAGUES.values()) if isinstance(LEAGUES, dict) else list(LEAGUES))))

    # Travel map.
    board = sorted(itins.values(), key=lambda t: -t["totals"]["miles"])
    for it in itins.values():
        for leg in it["legs"]:
            leg["box"] = leg["game_id"] in have_box
    (SITE_DIR / "travel.html").write_text(env.get_template("travel.html").render(
        d=data, board=board, travel_json=json.dumps(itins).replace("</", "<\\/")))

    # Home page again, now that we know which games have box score pages and travel context.
    for g in data["recent"]:
        g["box"] = g["game_id"] in have_box
    for g in data["upcoming"]:
        g["travel_home"] = ctx.get((g["game_id"], g["home"]["key"])) if g["home"].get("key") else None
        g["travel_away"] = ctx.get((g["game_id"], g["away"]["key"])) if g["away"].get("key") else None
    # Game previews: the model's projection, leans, players to watch, line, rest and travel.
    # Inside WINDOW_HOURS of tip a preview also gets a written story, saved so it can sit under the recap later.
    preview_tpl = env.get_template("preview.html")
    prep_tpl = env.get_template("prep.html")
    gamer_tpl = env.get_template("gamer.html")

    def coach_for(key: str) -> dict[str, Any]:
        return players.team_context(key).get("coach") or {}
    for g in previews:
        story, ld = None, None
        if preview_story.due(g, built_at):
            story = preview_story.write(g, data["standings"], flavor)
            if story:
                story = preview_story.remember(previews_saved, g, story, built_at)
                ld = json.dumps(preview_story.json_ld(g, story, story["published"], story["modified"],
                                                      site_chrome.SITE_NAME)).replace("</", "<\\/")
                desk.append({"href": f"games/{g['game_id']}.html", "title": story["headline"], "kind": "preview",
                             "published": story["published"], "dek": (story.get("paragraphs") or [""])[0], "photo": None})
                if g["game_id"] not in CANON:
                    news_items.append((f"games/{g['game_id']}.html", story["headline"], story["published"]))
        (SITE_DIR / "games" / f"{g['game_id']}.html").write_text(preview_tpl.render(
            d=data, g=g, teamlinks=teamlinks, fmt_spread=fmt_spread, game_notes=notes_by_game.get(g["game_id"], []),
            story=story, ld_json=ld, watch_line=schedule_view.watch_line(g, school(g["away"]["name"]), school(g["home"]["name"])),
            event_ld=json.dumps(schedule_view.event_ld(g, school(g["away"]["name"]), school(g["home"]["name"]),
                                                       site_chrome.SITE_URL + f"games/{g['game_id']}.html")).replace("</", "<\\/")))
        (SITE_DIR / "games" / f"{g['game_id']}-notes.html").write_text(prep_tpl.render(
            d=data, g=g, p=prep.context(g, games, standings, profiles, coach_for, (m or {}).get("opp_form") or {})))
        # The Daily Gamer (Dec 2026): the broadcaster's prep kit for the same game.
        try:
            gx = dailygamer.context(g, LEAGUE.short)
            if gx["has_any"]:
                (SITE_DIR / "games" / f"{g['game_id']}-gamer.html").write_text(gamer_tpl.render(d=data, g=g, gx=gx))
        except Exception as exc:  # noqa: BLE001 - the site must still publish
            print(f"gamer {g['game_id']}: skipped ({exc!r})")
    preview_story.save(previews_saved)
    # Every dispatch is news (Dec 5 2026, Matthew: "Would love all of these dispatches to be formatted to land on
    # Google News"; "Post everything to Bluesky until we get pushback"). The news sitemap tells Google News, and
    # mac.social posts what it lists to Bluesky (Threads link posts stay off: the Threads cap).
    for n in dispatches:
        if n.get("title") or n.get("game"):
            news_items.append((n["href"], (n.get("search_title") or dispatch_title(n))[:110], n["published"]))
    (SITE_DIR / "news-sitemap.xml").write_text(site_chrome.news_sitemap(news_items, built_at))
    desk.sort(key=lambda x: x["published"], reverse=True)
    # The Bricks Score picks the lead (mac.frontscore); on this edition's own front only its own home teams
    # carry weight. "Around the mid-majors" is the night's top finals from the other editions.
    around = []
    try:
        fs = frontscore.Scorer()
        desk = frontscore.rank(desk, fs, edition=LEAGUE.key)
        around = frontscore.around(fs, LEAGUE.key, built_at.astimezone(ZoneInfo("America/New_York")).date().isoformat())
    except Exception as e:  # the front page must build even if a data file is bad
        print("frontscore: skipped,", repr(e))
    for a in around:
        a["href"] = ("" if not LEAGUE.path else "../") + a["href"]
        a["color"] = hub.CONF_COLORS.get(a["key"], "#a8441c")
    now_utc = built_at.astimezone(timezone.utc)
    for x in desk:
        try:
            x["age"] = hub._age(datetime.fromisoformat(x["published"].replace("Z", "+00:00")), now_utc)
        except ValueError:
            x["age"] = ""
    # The AAO News Service wire (Dec 18 2026): this conference's newest wire stories get their own red strip.
    # The "From the wire" strip shows a plain-text dek: drop link targets left over from the story's Markdown.
    wire_front = [{**n, "text": re.sub(r"\]?\((?:https?://|/|\.\./)[^)\s]*\)", "", (n.get("text") or "").replace("[", ""))}
                  for n in dispatches if n.get("wire")][:4]
    write_front(index.render(d=data, desk=desk[:6], wire=wire_front, around=around, scene=scene, window=window_rows, house=house, data_json=json.dumps(data).replace("</", "<\\/")))
    # Schedule & TV: this week's grid plus every game, with lines, model and rest/travel for the next 8 days.
    (SITE_DIR / "tv.html").write_text(env.get_template("tv.html").render(
        d=data, weeks=schedule_view.group_by_week(season), counts=schedule_view.tv_counts(season, TEAMS),
        now_iso=data["generated_at"], notes_by_game=notes_by_game))

    for team in TEAMS:
        for p in profiles[team.key]:
            for gl in p.get("game_log", []):
                gl["box"] = gl["game_id"] in have_box
    # A page per player: bio, hometown, season line, last game, game log.
    (SITE_DIR / "players").mkdir(exist_ok=True)
    player_tpl = env.get_template("player.html")
    for plist in profiles.values():
        for p in plist:
            pc = player_pages.context(p, SEASON_LABEL)
            ld = player_pages.json_ld(pc, site_chrome.SITE_NAME)
            (SITE_DIR / pc["path"]).write_text(player_tpl.render(
                d=data, notes=notes_by_player.get(p["espn_id"], []), ld_json=json.dumps(ld).replace("</", "<\\/"), **pc))
    env.globals["phref"] = phref
    team_tpl = env.get_template("team.html")
    from . import honors
    try:
        team_honors = honors.season(LEAGUE, now)
    except Exception as e:  # a bad box score or line file must not take the team pages down
        print(f"honors: skipped ({e})")
        team_honors = {}
    team_films = honors.films()
    team_songs = honors.fight_songs()
    for team in TEAMS:
        html = team_tpl.render(
            d=data,
            team=team,
            rec=standings[team.key],
            poll_rank=data["poll_rank"].get(team.key),
            ctx=players.team_context(team.key),
            profiles=profiles[team.key],
            others=players.coverage_not_on_roster(team.key, profiles[team.key]),
            games=[schedule_view.decorate({**tg, "box": tg["game_id"] in have_box, "trav": ctx.get((tg["game_id"], team.key))}) for tg in team_games(team.key, games, history, espn_lines)],
            itin=itins[team.key],
            team_news=notes.merge_feed(news.view(now, team.key, limit=12), dispatches, now, root="../", team_key=team.key, limit=12),
            team_notes=notes.for_team(dispatches, team.key), player_notes=notes_by_player,
            rating=next((t for t in m["mac"] if t["key"] == team.key), None) if m else None,
            proj={u["game_id"]: u for u in m["upcoming"]} if m else {},
            mvs={u["game_id"]: model_view.view(u) for u in m["upcoming"]} if m else {},
            prate=prate, prate_n=len(prate),
            town=gamer.around_town(team.key, flavor, on),
            town_page=towns.team_link(team.key), team_aka=towns.aka(team.key),
            team_ld=json.dumps(towns.team_ld(team, LEAGUE, games, SITE_URL, SITE_BASE)).replace("</", "<\\/"),
            press_desk=press.desk(team.key),
            page3=page3.view(team.key, weekly.paper(LEAGUE.key), press.desk(team.key)),
            team_films=team_films.get(team.key, []), team_song=team_songs.get(team.key), team_honors=team_honors.get(team.key, []),
            backdrop=local.backdrop(team.key) if LEAGUE.key in local.BETA else None,
            local_ad=local.ad(team.key, press.desk(team.key), team.short) if LEAGUE.key in local.BETA else None,
        )
        (SITE_DIR / "teams" / f"{team.key}.html").write_text(html)
        # Roster page: "<school> basketball roster" is a steady search (Search Console, Nov 30 2026).
        def _num(p: dict[str, Any]) -> tuple[int, str]:
            try:
                return (int(str(p.get("jersey"))), p["name"])
            except (TypeError, ValueError):
                return (999, p["name"])
        (SITE_DIR / "teams" / f"{team.key}-roster.html").write_text(env.get_template("roster.html").render(
            d=data, team=team, profiles=sorted(profiles[team.key], key=_num), phref=phref,
            town_page=towns.team_link(team.key), team_aka=towns.aka(team.key)))
    (SITE_DIR / "players.json").write_text(json.dumps(profiles))
    # Standings on a page of their own: "<conference> basketball standings", "what conference is X in" and
    # "<conference> map" are steady searches (Search Console, Nov 30 2026).
    (SITE_DIR / "standings.html").write_text(env.get_template("standings.html").render(
        d=data, members=[{"key": t.key, "name": t.name, "town": towns.team_link(t.key)} for t in sorted(TEAMS, key=lambda t: t.name)]))
    if LEAGUE.key in local.BETA:
        local.publish(SITE_DIR.joinpath(*[".."] * LEAGUE.path.count("/")).resolve())

    if m:
        (SITE_DIR / "ratings.html").write_text(env.get_template("ratings.html").render(d=data, m=model_page_context(m)))
        if m.get("players"):
            (SITE_DIR / "players.html").write_text(env.get_template("players.html").render(d=data, pr=m["players"], teamlinks=[{"key": t.key, "short": t.short, "abbr": t.abbr} for t in TEAMS]))
        (SITE_DIR / "model.json").write_text(json.dumps({k: v for k, v in m.items() if k not in ("all_teams", "scatter", "book", "opp_form")}, default=str))
        if LEAGUE.has("book"):
            render_book(env, data, m.get("book"))
        render_power(env, data, m, games, standings, profiles, now)
    if LEAGUE.has("notes"):
        render_notes(env, data, season, dispatches, notes_by_game, profiles)
    render_weekly(env, data, dispatches)

    static = TEMPLATES_DIR / "static"
    if static.exists():
        # Dec 8 2026: the podcast audio (~150 MB) is only played from the site root (tops.html, podcast/feed.xml).
        # Copying it into all 27 editions made the Pages upload ~4.7 GB (limit 1 GB); deploys timed out and the
        # live site crawled. Editions get the rest of static/ only.
        # The New Year's film (Dec 31 2026) is root only for the same reason.
        skip = shutil.ignore_patterns("podcast", "newyear") if LEAGUE.path else None
        shutil.copytree(static, SITE_DIR / "static", dirs_exist_ok=True, ignore=skip)
    finish_site(games, have_box, profiles, standings, m)
    return str(SITE_DIR / HOME)


def scene_setters(tonight: list[dict[str, Any]], flavor: dict[str, Any], on: str, most: int = 4) -> list[dict[str, Any]]:
    """One research-desk note per upcoming game, from the home school (the road team's when the home side is not ours)."""
    out, used = [], set()
    for g in tonight:
        h, a = g.get("home") or {}, g.get("away") or {}
        for side, home in ((h, not g.get("neutral_site")), (a, False)):
            key = side.get("key")
            if not key or key in used:
                continue
            t = gamer.around_town(key, flavor, on, n=1, home=home)
            if t:
                used.add(key)
                out.append({"game": f"{a.get('name') or a.get('abbr')} at {h.get('name') or h.get('abbr')}",
                            "when": (g.get("et") or {}).get("day_label", ""), "key": key, "team": side.get("name") or key,
                            "where": (t["floor"] + (", " + t["town"] if t["town"] else "")) if home and t["floor"] else t["town"],
                            **t["notes"][0]})
                break
        if len(out) >= most:
            break
    return out


_NOINDEX = re.compile(r'<meta name="robots" content="[^"]*noindex', re.I)
_DATE_MODIFIED = re.compile(r'"dateModified":\s*"(\d{4}-\d\d-\d\dT[0-9:]+(?:Z|[+-]\d\d:\d\d))"')
CANON: dict[str, str] = {}  # game id -> canonical URL in another edition; those pages stay out of our sitemaps


def canon_games(games: list[dict[str, Any]]) -> dict[str, str]:
    """A game between two of our conferences gets a page in both; the first edition in LEAGUES order owns it."""
    out = {}
    for g in games:
        owner = hub.game_owner(g["home"].get("espn_id"), g["away"].get("espn_id"))
        if owner and owner.key != LEAGUE.key:
            out[g["game_id"]] = f"{SITE_BASE}{owner.path}games/{g['game_id']}.html"
    return out


def write_front(html: str) -> None:
    """The edition's front page. The MAC's sits in mac/ but its links are written for the root,
    so it gets <base href="../"> and its same-page #links point at itself."""
    if HOME == "index.html":
        (SITE_DIR / "index.html").write_text(html)
        return
    html = html.replace("<head>", '<head>\n<base href="../">', 1).replace('href="#', f'href="{HOME}#')
    (SITE_DIR / HOME).parent.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / HOME).write_text(html)


def all_player_pages() -> dict[str, str]:
    """{espn_id: '<edition path>players/....html'} for every rostered player in every edition, from the site root.

    Each edition writes a page per rostered player, so a box score can link the other team's players too.
    """
    out: dict[str, str] = {}
    for lg in LEAGUES.values():
        f = lg.data_dir / "rosters.json"
        if not f.exists():
            continue
        try:
            rosters = json.loads(f.read_text()).get("rosters") or {}
        except ValueError:
            continue
        for plist in rosters.values():
            for pl in plist if isinstance(plist, list) else []:
                if pl.get("espn_id") and pl.get("name"):
                    out.setdefault(str(pl["espn_id"]), lg.path + player_pages.path(pl))
    return out


def league_links() -> list[dict[str, Any]]:
    """Every edition, with its path from the site root, for the league switcher."""
    return [{"key": lg.key, "short": lg.short, "name": lg.name, "path": lg.path, "on": lg.key == LEAGUE.key,
             "region": lg.region, "home": hub.front_page(lg)} for lg in LEAGUES.values()]


def render_notes(env: Environment, data: dict[str, Any], season: list[dict[str, Any]],
                 dispatches: list[dict[str, Any]], notes_by_game: dict[str, list[dict[str, Any]]],
                 profiles: dict[str, list[dict[str, Any]]]) -> None:
    """Fieldhouse Notes page. The author panel lists every MAC game, recent and upcoming first."""
    now = datetime.fromisoformat(data["generated_at"])
    links, rows, game_keys = {}, [], {}
    key_abbr = {t.key: t.abbr for t in TEAMS}
    for g in season:
        game_keys[g["game_id"]] = [k for k in (g["home"].get("key"), g["away"].get("key")) if k]
        a, h = g["away"], g["home"]
        label = f"{a.get('short') or a['name']} {'vs' if g.get('neutral_site') else 'at'} {h.get('short') or h['name']}"
        if g.get("completed") and a.get("score") is not None:
            label += f", {a['score']}-{h['score']}"
        href = f"games/{g['game_id']}.html" if g.get("box") else f"tv.html#g{g['game_id']}"
        links[g["game_id"]] = {"href": href, "label": label}
        when = datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
        rows.append({"game_id": g["game_id"], "label": label, "href": href, "when": f"{g['et']['weekday']} {g['et']['md']}",
                     "dt": when, "title": f"{a.get('abbr') or a['name']} at {h.get('abbr') or h['name']}",
                     "count": len(notes_by_game.get(g["game_id"], []))})
    week = timedelta(days=7)
    groups = [
        ("Last 7 days", sorted((r for r in rows if now - week <= r["dt"] <= now), key=lambda r: r["dt"], reverse=True)),
        ("Next 7 days", sorted((r for r in rows if now < r["dt"] <= now + week), key=lambda r: r["dt"])),
        ("Earlier this season", sorted((r for r in rows if r["dt"] < now - week), key=lambda r: r["dt"], reverse=True)),
        ("Later this season", sorted((r for r in rows if r["dt"] > now + week), key=lambda r: r["dt"])),
    ]
    # Author desk: private page for writing dispatches (noindex, not in nav, sitemap or search).
    by_season = {g["game_id"]: g for g in season}
    players_list = sorted(({"id": str(p["espn_id"]), "name": p["name"], "label": f"{p['name']} ({key_abbr.get(key, key)})"}
                           for key, plist in profiles.items() for p in plist), key=lambda p: p["label"])
    desk = {
        "games": [{"id": r["game_id"], "label": f"{r['when']} · {r['label']}", "teams": game_keys.get(r["game_id"], []),
                   "also": " ".join(key_abbr.get(k, k) for k in game_keys.get(r["game_id"], [])),  # "WMU" finds the game too
                   "short": r["title"],
                   # Copy post after Publish (Dec 5 2026): who, where and when, in words that read right later.
                   "post": post_line(by_season.get(r["game_id"])),
                   "day": r["dt"].astimezone(ZoneInfo("America/New_York")).date().isoformat()}  # for the desk's one-tap game buttons
                  for r in sorted(rows, key=lambda r: r["dt"])],
        "players": players_list,
        "teams": [{"key": t.key, "short": t.short} for t in TEAMS],
        "kinds": {k: [v[0], f'<svg class="fh-ic k-{k}" viewBox="0 0 20 20" width="15" height="15" aria-hidden="true">{v[1]}</svg>'] for k, v in notes.KINDS.items()},
        "aliases": notes.ALIASES,
        "editor": _editor_name(),  # a "By <editor>" line in a brought-in story is dropped, not made a byline
    }
    (SITE_DIR / "desk.html").write_text(env.get_template("desk.html").render(
        d=data, games=desk["games"], players=players_list, editor_email=_editor_email(),
        desk_json=json.dumps(desk).replace("</", "<\\/")))

    # Every dispatch gets its own permanent page (Dec 5 2026): original articles at articles/<slug>.html, the rest at
    # notes/<slug>.html. A game-night dispatch names the game, the gym and (once it's in) the final, so a link
    # shared on Threads or Bluesky that night still reads right weeks later.
    by_id = {g["game_id"]: g for g in season}
    for n in dispatches:
        n["game"] = dispatch_game(by_id.get(str(n.get("game_id") or "")), links)
        n["same_game"] = [x for x in notes_by_game.get(str(n.get("game_id") or ""), []) if x["slug"] != n["slug"]][:6]
    art_tpl = env.get_template("article.html")
    # A story refiled to another conference leaves a forwarding page at its old address (Dec 12 2026).
    for href, url in notes.moved_away() if LEAGUE.has("notes") else []:
        (SITE_DIR / href).parent.mkdir(parents=True, exist_ok=True)
        (SITE_DIR / href).write_text(site_chrome.forward(url))
    # Every story gets a link preview of its own (Dec 7 2026; photo and poster cards Dec 14 2026: Matthew wanted
    # cards with pull on Bluesky). A story with a photo wears it under or beside its headline; one without gets a
    # poster in its team's color. A dispatch whose clip is on YouTube keeps the video's own frame.
    team_color = {t.key: t.color for t in TEAMS}
    for n in dispatches:
        n["card"] = None
        if n.get("video") and n.get("clip") and not n.get("photos"):
            continue
        kick = {"elevators": "Elevators", "watch": "All-Conference Watch"}.get((n.get("box") or {}).get("kind", ""), "Fieldhouse Notes")
        if n.get("wire"):
            kick = "AAO News Service"
        kicker, title = f"{kick} · {LEAGUE.short}", n.get("title") or dispatch_title(n) or "Fieldhouse Notes"
        deck, by = (n.get("text") or "")[:220], n.get("author") or ""
        try:
            photo = notes.PHOTOS_DIR / n["photos"][0]["file"] if n.get("photos") else None
            if photo and photo.exists():
                site_chrome.photo_card(SITE_DIR / "static" / "og" / f"note-{n['slug']}.jpg", photo, kicker, title, deck, by)
                n["card"] = f"static/og/note-{n['slug']}.jpg"
            elif not n.get("photos"):
                color = "#9f1820" if n.get("wire") else next((team_color[k] for k in n.get("teams") or [] if team_color.get(k)), site_chrome.BRAND)
                site_chrome.poster_card(SITE_DIR / "static" / "og" / f"note-{n['slug']}.png", kicker, title, deck, by, color)
                n["card"] = f"static/og/note-{n['slug']}.png"
        except Exception as exc:  # noqa: BLE001 - a preview image must never stop the page
            print(f"story card {n['slug']}: skipped ({exc!r})")
    for n in dispatches:
        if not n.get("article"):
            (SITE_DIR / "notes").mkdir(parents=True, exist_ok=True)
            g = n["game"]
            ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": (n.get("search_title") or dispatch_title(n))[:110],
                  "datePublished": n["published"], "dateModified": n["published"],
                  "mainEntityOfPage": f"{site_chrome.SITE_URL}notes/{n['slug']}.html", "description": n["text"][:200],
                  "author": ({"@type": "Person", "name": n["author"]} if n.get("author")
                             else {"@type": "Organization", "name": "Hardwood Bricks", "url": "https://hardwoodbricks.com/"}),
                  "publisher": {"@type": "Organization", "name": "Hardwood Bricks", "url": "https://hardwoodbricks.com/"}}
            if n["photos"]:
                ld["image"] = [f"{site_chrome.SITE_URL}{ph['src']}" for ph in n["photos"][:3]]
            if g and g.get("venue"):
                ld["contentLocation"] = {"@type": "Place", "name": g["venue"]}
            (SITE_DIR / "notes" / f"{n['slug']}.html").write_text(art_tpl.render(
                d=data, n=n, ld_json=json.dumps(ld).replace("</", "<\\/"), page_heading=dispatch_title(n)))
            continue
        if n.get("article"):
            (SITE_DIR / "articles").mkdir(parents=True, exist_ok=True)
            ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": (n.get("search_title") or dispatch_title(n) or "Article")[:110],
                  "datePublished": n["published"], "dateModified": n["published"],
                  "mainEntityOfPage": f"{site_chrome.SITE_URL}articles/{n['slug']}.html",
                  "description": n["text"][:200],
                  "author": ({"@type": "Organization" if n.get("wire") else "Person", "name": n["author"]} if n.get("author")
                             else {"@type": "Organization", "name": "Hardwood Bricks", "url": "https://hardwoodbricks.com/"}),
                  "publisher": {"@type": "Organization", "name": "Hardwood Bricks", "url": "https://hardwoodbricks.com/"}}
            if n["photos"]:
                ld["image"] = [f"{site_chrome.SITE_URL}{ph['src']}" for ph in n["photos"][:3]]
            if n.get("dateline"):
                ld["dateline"] = n["dateline"]
            about = [t for t in data["teams"] if t["key"] in n["teams"]]
            if n.get("tags"):
                ld["keywords"] = ", ".join(t["name"] for t in n["tags"])
                ld["mentions"] = [{"@type": "Person", "name": t["name"]} for t in n["tags"] if t["kind"] in ("Coach", "Player")]
            if about:
                ld["about"] = [{"@type": "SportsTeam", "name": t.get("name") or t.get("short"), "url": f"{site_chrome.SITE_URL}teams/{t['key']}.html"} for t in about]
            (SITE_DIR / "articles" / f"{n['slug']}.html").write_text(art_tpl.render(
                d=data, n=n, ld_json=json.dumps(ld).replace("</", "<\\/"), page_heading=dispatch_title(n)))

    (SITE_DIR / "notes.html").write_text(env.get_template("notes.html").render(
        d=data, notes=dispatches, game_links=links, author_games=[(k, v) for k, v in groups if v],
        player_links={str(p["espn_id"]): {"href": f"teams/{key}.html#p{p['espn_id']}", "label": p["name"]}
                      for key, plist in profiles.items() for p in plist}))


_SHORT: dict[str, str] = {}  # team key -> short name, every edition's teams


def dispatch_game(g: dict[str, Any] | None, links: dict[str, dict[str, str]]) -> dict[str, Any] | None:
    """The game a dispatch is filed to, in words that don't go stale: who, where, when and (once it's in) the final."""
    if not g:
        return None
    a, h = g["away"], g["home"]
    if not _SHORT:
        from .config import LEAGUES
        for lg in LEAGUES.values():
            for t in lg.teams:
                _SHORT.setdefault(t.key, t.short)
    an = a.get("short") or _SHORT.get(a.get("key") or "") or a["name"]
    hn = h.get("short") or _SHORT.get(h.get("key") or "") or h["name"]
    try:
        day = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York"))
        when = day.strftime("%b %-d, %Y")
    except (ValueError, KeyError):
        when = ""
    final = ""
    if g.get("completed") and a.get("score") is not None and h.get("score") is not None:
        (wn, ws), (ln, ls) = sorted(((an, a["score"]), (hn, h["score"])), key=lambda x: -x[1])
        final = f"Final: {wn} {ws}, {ln} {ls}"
    place = ", ".join(x for x in (g.get("venue_city"), g.get("venue_state")) if x)
    return {"matchup": f"{an} {'vs.' if g.get('neutral_site') else 'at'} {hn}", "when": when, "final": final,
            "venue": g.get("venue") or "", "place": place, "href": (links.get(g["game_id"]) or {}).get("href", ""),
            "teams": [k for k in (a.get("key"), h.get("key")) if k]}


def post_line(g: dict[str, Any] | None) -> str:
    """"Rider at Canisius · Koessler Athletic Center, Buffalo, NY · Dec 4, 2026" for a social post about the game."""
    x = dispatch_game(g, {})
    if not x:
        return ""
    where = ", ".join(v for v in (x["venue"], x["place"]) if v)
    return " · ".join(v for v in (x["matchup"], where, x["when"]) if v)


def dispatch_title(n: dict[str, Any]) -> str:
    """A search- and share-friendly title: "Rider at Canisius, Dec 4, 2026: <headline>" for a game note."""
    g, t = n.get("game"), n.get("title") or ""
    if g:
        lead = f"{g['matchup']}, {g['when']}" if g["when"] else g["matchup"]
        return f"{lead}: {t}" if t else f"{lead}: from the gym"
    return t or f"Fieldhouse Notes, {n.get('date', '')}"


def render_weekly(env: Environment, data: dict[str, Any], dispatches: list[dict[str, Any]]) -> None:
    """BricksIt Weekly: weekly/<NNN>.html for every issue, and weekly.html for the newest."""
    files = weekly.issues()
    if not files:
        return
    tpl = env.get_template("weekly.html")
    (SITE_DIR / "weekly").mkdir(exist_ok=True)
    up = "../" * (LEAGUE.path.count("/"))  # from this edition's folder back to the site root
    others = [{"short": lg.short, "href": f"{up}{lg.path}weekly.html"} for lg in LEAGUES.values()
              if lg.key != LEAGUE.key and weekly.issues(lg.key)]
    pages = weekly.archive()
    for i, f in enumerate(files):
        ctx = weekly.context(json.loads(f.read_text()), data, dispatches)
        pp = ctx.get("paper")
        if pp and pp["photo"]:
            # The paper's own picture of its home city first, else a credited backdrop of a school in the lead.
            ctx["photo"] = pp.get("image") or weekly.photo(ctx["issue"], list(TEAMS), {k: b for t in TEAMS if (b := local.backdrop(t.key)) for k in [t.key]})
            if ctx["photo"]:
                local.publish(SITE_DIR.joinpath(*[".."] * LEAGUE.path.count("/")).resolve())
        ctx["art"] = weekly.lead_art(ctx["issue"], LEAGUE.key, list(TEAMS))
        kw = dict(d=data, accent=pp["accent"] if pp else hub.CONF_COLORS.get(LEAGUE.key, "#a8441c"),
                  path_front=f"weekly/{f.stem}.html", has_archive=bool(pages), volume=weekly.VOLUME, **ctx)
        (SITE_DIR / "weekly" / f"{f.stem}.html").write_text(tpl.render(
            root="../", path=f"weekly/{f.stem}.html", others=[{**o, "href": "../" + o["href"]} for o in others], **kw))
        if i == len(files) - 1:
            (SITE_DIR / "weekly.html").write_text(tpl.render(root="", path="weekly.html", latest=True, others=others, **kw))
            cards = weekly.gallery(LEAGUE.key, list(TEAMS))
            if cards:  # the conference's team cards, one page, linked from the issue (never all teams on the issue itself)
                weekly.publish_art(SITE_DIR.joinpath(*[".."] * LEAGUE.path.count("/")).resolve(), LEAGUE.key)
                (SITE_DIR / "weekly" / "cards.html").write_text(tpl.render(
                    root="../", path="weekly/cards.html", cards_index=cards, others=[{**o, "href": "../" + o["href"]} for o in others], **kw))
            if pages:  # the archive index rides on the newest issue's paper
                (SITE_DIR / "weekly" / "pages.html").write_text(tpl.render(
                    root="../", path="weekly/pages.html", pages_index=pages, others=[{**o, "href": "../" + o["href"]} for o in others], **kw))
        # Matthew's pages, each on its own shareable page where it first ran (Vol., No.)
        for x in ctx.get("extras") or []:
            if not x["reprint"]:
                (SITE_DIR / x["href"]).write_text(tpl.render(
                    root="../", path=x["href"], only=x, others=[{**o, "href": "../" + o["href"]} for o in others], **kw))


def render_power(env: Environment, data: dict[str, Any], m: dict[str, Any], games: list[dict[str, Any]],
                 standings: dict[str, dict[str, Any]], profiles: dict[str, list[dict[str, Any]]], now: datetime) -> None:
    """power.html (this week's frozen ranking and capsules) and power/<monday>.html for every week."""
    idx = m.get("power") or []
    if not idx:
        return
    power.freeze(idx, games, standings, profiles, now)
    wks = power.weeks()
    tpl = env.get_template("power.html")
    (SITE_DIR / "power").mkdir(exist_ok=True)
    live = {t["key"]: t for t in idx}
    for i, w in enumerate(wks):
        snap = power.load(w)
        kw = dict(d=data, snap=snap, caps=power.capsules(w), weeks=wks, live=live,
                  prev_week=wks[i - 1] if i else None, next_week=wks[i + 1] if i + 1 < len(wks) else None)
        (SITE_DIR / "power" / f"{w}.html").write_text(tpl.render(root="../", path=f"power/{w}.html", **kw))
        if i == len(wks) - 1:
            (SITE_DIR / "power.html").write_text(tpl.render(root="", path="power.html", latest=True, **kw))


def render_book(env: Environment, data: dict[str, Any], b: dict[str, Any] | None) -> None:
    """The Book: every conference's tables as site/book/<slug>.json plus book.html. Derived, never committed."""
    if not b or not b.get("tables"):
        return
    out = SITE_DIR / "book"
    out.mkdir(exist_ok=True)
    for slug, t in b["tables"].items():
        (out / f"{slug}.json").write_text(json.dumps(t, separators=(",", ":")))
    (out / "index.json").write_text(json.dumps(b["conferences"], separators=(",", ":")))
    first = b["tables"].get("mac") or next(iter(b["tables"].values()))
    (SITE_DIR / "book.html").write_text(env.get_template("book.html").render(
        d=data, b=b, first=first, first_json=json.dumps(first, separators=(",", ":")).replace("</", "<\\/")))


def finish_site(games: list[dict[str, Any]], have_box: set[str], profiles: dict[str, list[dict[str, Any]]],
                standings: dict[str, dict[str, Any]], m: dict | None) -> None:
    """Section anchors, search index, team colors, share cards, manifest, robots, sitemap."""
    (SITE_DIR / "static").mkdir(exist_ok=True)
    (SITE_DIR / "static" / "teams.css").write_text(site_chrome.teams_css())

    if not LEAGUE.path:
        hub.build()  # first pass, so the hub is in the MAC sitemap; rebuilt below after robots.txt
    # Only this edition's pages: the MAC lives at the root, so skip the other editions' folders under it.
    others = tuple(SITE_DIR / lg.path for lg in LEAGUES.values() if lg.path and lg.key != LEAGUE.key)
    pages = sorted(p for p in SITE_DIR.rglob("*.html") if not any(p.is_relative_to(o) for o in others))
    sections: dict[str, list[tuple[str, str]]] = {}
    for f in pages:
        rel = f.relative_to(SITE_DIR).as_posix()
        html, found = site_chrome.anchor_sections(f.read_text())
        f.write_text(html)
        if rel != "desk.html":
            sections[rel] = found

    coaches = {t.key: (players.team_context(t.key).get("coach") or {}).get("name") or "" for t in TEAMS}
    mac_games = [schedule_view.decorate(dict(g)) for g in games if g["home"].get("key") or g["away"].get("key")]

    def et_label(g: dict[str, Any]) -> str:
        e = schedule_view.et_fields(g)
        return f"{e['weekday']} {e['md']}, {e['time']} ET" if e.get("time") else f"{e['weekday']} {e['md']}"

    items = site_chrome.build_search_index(sections, mac_games, have_box, profiles, coaches, standings, et_label)
    (SITE_DIR / "search.json").write_text(json.dumps({"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                      "items": items}, separators=(",", ":")))
    access.lock_site(SITE_DIR)  # no-op unless ACCESS_CODE is set; after the search index so sections are still indexed

    (SITE_DIR / "manifest.webmanifest").write_text(site_chrome.manifest())
    if LEAGUE.has("notes"):
        (SITE_DIR / "desk.webmanifest").write_text(site_chrome.desk_manifest())
    (SITE_DIR / "robots.txt").write_text(site_chrome.robots())
    if not LEAGUE.path:  # the root: the all-conference hub and the robots.txt crawlers actually read
        hub.build()
        for root_page in ("masthead.html", "media.html", "privacy.html"):
            if SITE_DIR / root_page not in pages:
                pages.append(SITE_DIR / root_page)
    # Never list a page that asks search engines to stay away (desk shortcuts like darin/, the Den embed):
    # Search Console flags every one as "Excluded by 'noindex' tag" (Matthew, Nov 26 2026).
    def _noindex(f: Path) -> bool:
        try:
            return bool(_NOINDEX.search(f.read_text(errors="ignore")[:4000]))
        except OSError:
            return False
    listed = [f for f in pages if not f.name.startswith("_") and f.name != "desk.html"
              and not (f.parent.name == "games" and f.stem in CANON) and (SITE_NOINDEX or not _noindex(f))]
    # Game pages carry a real dateModified (the recap's last rewrite); hand it to Google as <lastmod> so a
    # fresh final gets recrawled ahead of the thousands of unchanged pages (Matthew, Dec 11 2026).
    lastmod: dict[str, str] = {}
    for f in listed:
        if f.parent.name == "games":
            try:
                dm = _DATE_MODIFIED.search(f.read_text(errors="ignore"))  # not `m`: that is the model, used below
            except OSError:
                dm = None
            if dm:
                lastmod[f.relative_to(SITE_DIR).as_posix()] = dm.group(1)
    # Player and team pages change when that team plays, so their honest <lastmod> is the last final. Without
    # it Google had no way to rank ~4,800 of them for crawling ("Discovered - currently not indexed", Dec 2026).
    try:
        from . import player_pages
        last_final: dict[str, str] = {}
        for g in games:
            if g.get("completed") and g.get("date"):
                for side in ("home", "away"):
                    k = (g.get(side) or {}).get("key")
                    if k and g["date"] > last_final.get(k, ""):
                        last_final[k] = g["date"]
        for k, day in last_final.items():
            lastmod.setdefault(f"teams/{k}.html", day)
            lastmod.setdefault(f"teams/{k}-roster.html", day)
        for plist in profiles.values():
            for pl in plist:
                days = [gl.get("date") for gl in pl.get("game_log", []) if gl.get("date")]
                if days:
                    lastmod.setdefault(player_pages.path(pl), max(days))
    except Exception as exc:  # noqa: BLE001 - a sitemap hint must never stop the site publishing
        print(f"sitemap lastmod: skipped ({exc})")
    (SITE_DIR / "sitemap.xml").write_text(site_chrome.sitemap(
        (f.relative_to(SITE_DIR).as_posix() for f in listed), lastmod))

    if not site_chrome.pillow_ok():
        print("share cards: skipped (Pillow not installed)")
        return
    og = SITE_DIR / "static" / "og"
    for size, name in ((180, "icon-180.png"), (192, "icon-192.png"), (512, "icon-512.png")):
        site_chrome.app_icon(og / name, size)
    site_chrome.share_card(og / "site.png", site_chrome.SITE_NAME,
                           f"{LEAGUE.short} men's basketball: scores, lines from ten books, ratings, TV, travel and news for all {len(TEAMS)} teams.",
                           kicker=f"{LEAGUE.short} MEN'S BASKETBALL {SEASON_LABEL}")
    for path, label, purpose, accent, _ in site_chrome.PAGES[1:]:
        site_chrome.share_card(og / f"{path[:-5]}.png", label, purpose, accent=site_chrome.GOLD)
    if LEAGUE.has("x"):  # follow.html is not in the menu, so it gets its card here
        site_chrome.share_card(og / "follow.png", f"{LEAGUE.short} on X", "Team, coach, player and media accounts to follow, one checklist.",
                               accent=site_chrome.GOLD)
    ratings = {t["key"]: t for t in (m or {}).get("mac", [])}
    for t in TEAMS:
        rec = standings.get(t.key, {})
        lines = [f"{rec.get('w', 0)}-{rec.get('l', 0)} overall · {rec.get('cw', 0)}-{rec.get('cl', 0)} {LEAGUE.short}"]
        r = ratings.get(t.key)
        if r:
            lines.append(f"Net rating {r['adj_em']:+.1f} per 100 · #{r['rk_adj_em']} in D-I")
        if coaches.get(t.key):
            lines.append(f"Coach {coaches[t.key]}")
        site_chrome.share_card(og / f"team-{t.key}.png", t.name, "Roster, player profiles, schedule, lines, travel and news.",
                               bg=t.color, accent=site_chrome.accent_for(t), lines=lines)
    colors = {t.key: t.color for t in TEAMS}
    by_id = {g["game_id"]: g for g in games}
    boxes = {b["game_id"]: b for b in load_boxscores()}
    jersey = {str(p.get("espn_id")): p.get("jersey") for ps in load_rosters().get("rosters", {}).values() for p in ps if p.get("jersey")}
    for gid in have_box:
        box = boxes.get(gid)
        if box:  # our own roster's jersey numbers onto the box rows, for the top-performer roundel
            box = {**box, "players": [{**p, "jersey": jersey.get(str(p.get("espn_id")))} for p in box.get("players", [])]}
        site_chrome.game_card(og / f"game-{gid}.png", by_id[gid], colors, box)
