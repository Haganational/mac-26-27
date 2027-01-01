import json
from unittest.mock import patch

import pytest

from mac import hub, notes
from mac.leagues import ALL


@pytest.fixture(autouse=True)
def _no_big_brick_lead(monkeypatch):
    """The Big Brick leads the real front page around an issue's date; these tests build the lead from recaps."""
    from mac import bigbrick
    monkeypatch.setattr(bigbrick, "front_lead", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _no_live_dispatches(tmp_path_factory, monkeypatch):
    """Keep the repo's real notes/dispatches out of these builds: a live pin (say Matthew's arena
    article) would take the lead slot and every front-page test would read it instead of its fixture.
    Tests that exercise pins point NOTES_DIR at their own folder."""
    monkeypatch.setattr(notes, "NOTES_DIR", tmp_path_factory.mktemp("no-notes"))


def _g(gid, home, away, done, **kw):
    return {"game_id": gid, "home": {"espn_id": home, "abbr": "H" + gid, "score": 70, "winner": True},
            "away": {"espn_id": away, "abbr": "A" + gid, "score": 60}, "completed": done,
            "et": {"weekday": "Wed", "time": "7 PM"}, "broadcasts": [{"name": "ESPN+"}], **kw}


def test_owner_is_first_edition_with_a_team():
    akron, ysu = ALL["mac"].teams[0].espn_id, next(t.espn_id for t in ALL["horizon"].teams if t.key == "youngstown-state")
    assert hub.game_owner(akron, ysu).key == "mac"
    assert hub.game_owner(ysu, "99999").key == "horizon"
    assert hub.game_owner("99999") is None


def test_build_links_canonical_copy_and_writes_robots(tmp_path):
    akron, ysu = ALL["mac"].teams[0].espn_id, next(t.espn_id for t in ALL["horizon"].teams if t.key == "youngstown-state")
    (tmp_path / "games").mkdir(); (tmp_path / "horizon" / "games").mkdir(parents=True)
    (tmp_path / "games" / "1.html").write_text("x"); (tmp_path / "horizon" / "games" / "1.html").write_text("x")
    (tmp_path / "data.json").write_text(json.dumps({"recent": [_g("1", akron, ysu, True)], "upcoming": [_g("2", akron, "99995", False)], "tonight": []}))
    (tmp_path / "horizon" / "data.json").write_text(json.dumps({"recent": [_g("1", akron, ysu, True)], "tonight": [_g("1", akron, ysu, True), _g("3", ysu, "99995", False)]}))
    hub.build(tmp_path, "https://x.com/")
    html = (tmp_path / "index.html").read_text()
    assert '<link rel="canonical" href="https://x.com/">' in html and 'href="mac/index.html"' in html
    assert html.count('href="games/1.html"') == 2 and "horizon/games/1.html" not in html, "the marquee board and the ribbon link the MAC copy Google indexes (the every-conference tiles left the front page Dec 14)"
    assert "A2 at Akron" in html and "A3 at Youngstown State" in html and "A1 at Akron" not in html, "finished games are not 'next up'"
    robots = (tmp_path / "robots.txt").read_text()
    assert "Sitemap: https://x.com/horizon/sitemap.xml" in robots and "Sitemap: https://x.com/news-sitemap.xml" in robots


def test_age_labels():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 11, 12, 17, tzinfo=timezone.utc)
    assert hub._age(now - timedelta(minutes=5), now) == "5m ago"
    assert hub._age(now - timedelta(hours=3), now) == "3h ago"
    assert hub._age(now - timedelta(hours=30), now) == "yesterday"


def test_front_page_leads_with_our_newest_recap(tmp_path):
    akron = ALL["mac"].teams[0].espn_id
    (tmp_path / "games").mkdir()
    (tmp_path / "data.json").write_text(json.dumps({"recent": [], "upcoming": [_g("2", akron, "99995", False)], "tonight": []}))
    page = '<meta property="og:description" content="{d}">\n<meta property="og:image" content="https://x.com/static/og/game-{i}.png">'
    (tmp_path / "games" / "7.html").write_text(page.format(d="Akron won going away.", i=7))
    (tmp_path / "games" / "8.html").write_text(page.format(d="Older one.", i=8))
    news = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
<url><loc>https://x.com/games/8.html</loc><news:news><news:publication_date>2026-11-11T02:00:00Z</news:publication_date><news:title>Ohio beat Kent State 70-60</news:title></news:news></url>
<url><loc>https://x.com/games/7.html</loc><news:news><news:publication_date>2026-11-12T02:00:00Z</news:publication_date><news:title>Akron rolled past Toledo 90-70</news:title></news:news></url>
</urlset>"""
    (tmp_path / "news-sitemap.xml").write_text(news)
    import mac.social as social
    old = social.SITE_BASE
    social.SITE_BASE = "https://x.com/"
    try:
        hub.build(tmp_path, "https://x.com/")
    finally:
        social.SITE_BASE = old
    html = (tmp_path / "index.html").read_text()
    lead = html.index('class="lead')
    assert html.index('Akron rolled past Toledo <span class="nw">90-70</span>') > lead
    assert "Akron won going away." not in html, "with the score card the dek would say the score a third time"
    assert 'href="games/7.html"' in html and "static/og/game-7.png" not in html, "the lead is type on ink, not the score card (Dec 4 2026)"
    assert html.index("Akron rolled past Toledo") < html.index("Ohio beat Kent State"), "newest first"


def test_front_page_lead_prefers_the_highlight_then_a_photo(tmp_path):
    akron = ALL["mac"].teams[0].espn_id
    (tmp_path / "games").mkdir()
    (tmp_path / "data.json").write_text(json.dumps({"recent": [], "upcoming": [_g("2", akron, "99995", False)], "tonight": []}))
    clip = ('<meta property="og:description" content="With video.">\n<meta property="og:image" content="https://x.com/static/og/game-7.png">\n'
            '<figure class="hl-video">\n      <div class="hl-frame"><iframe src="https://www.espn.com/core/video/iframe/_/id/42/endcard/false" title="t"></iframe></div></figure>')
    photo = '<meta property="og:description" content="With a photo.">\n<meta property="og:image" content="https://x.com/notes/photos/gym.jpg">'
    (tmp_path / "games" / "7.html").write_text(clip)
    (tmp_path / "games" / "8.html").write_text(photo)
    news = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
<url><loc>https://x.com/games/8.html</loc><news:news><news:publication_date>2026-11-11T02:00:00Z</news:publication_date><news:title>Ohio beat Kent State 70-60</news:title></news:news></url>
<url><loc>https://x.com/games/7.html</loc><news:news><news:publication_date>2026-11-12T02:00:00Z</news:publication_date><news:title>Akron rolled past Toledo 90-70</news:title></news:news></url>
</urlset>"""
    (tmp_path / "news-sitemap.xml").write_text(news)
    import mac.social as social
    old = social.SITE_BASE
    social.SITE_BASE = "https://x.com/"
    try:
        hub.build(tmp_path, "https://x.com/")
    finally:
        social.SITE_BASE = old
    html = (tmp_path / "index.html").read_text()
    lead = html[html.index('class="lead-clip"'):html.index('class="cards"') if 'class="cards"' in html else None]
    assert "espn.com/core/video/iframe/_/id/42" in lead and "With video." in lead
    assert 'src="static/og/game-7.png"' not in lead, "the clip replaces the score card"


def test_media_page_for_sids(tmp_path):
    (tmp_path / "data.json").write_text(json.dumps({"recent": [], "upcoming": [], "tonight": []}))
    mh = {"editor": "Pat Editor", "email": "press@x.com", "staff": [{"name": "Pat Editor", "title": "Editor and publisher"}],
          "media": {"in_person": "Home games in Northeast Ohio.", "samples": [{"title": "A good recap", "href": "games/9.html", "kind": "Recap"}]}}
    with patch.object(hub, "load_masthead", return_value=mh):
        hub.build(tmp_path, "https://x.com/")
    html = (tmp_path / "media.html").read_text()
    assert '<link rel="canonical" href="https://x.com/media.html">' in html
    assert "Pat Editor" in html and 'mailto:press@x.com' in html and "Home games in Northeast Ohio." in html
    assert 'href="games/9.html">A good recap' in html, "hand-picked samples win"
    assert 'notes.html">MAC</a>' in html, "editions with Fieldhouse Notes are linked"
    assert 'href="media.html"' in (tmp_path / "masthead.html").read_text()


def test_media_samples_fall_back_to_newest_stories():
    sts = [{"title": f"R{i}", "href": f"games/{i}.html", "kind": "recap", "league": "MAC"} for i in range(5)]
    sts.append({"title": "A at B prediction", "href": "games/p.html", "kind": "preview", "league": "MAC"})
    got = hub.media_samples({}, sts)
    assert [s["title"] for s in got] == ["R0", "R1", "R2", "A at B prediction"]


def test_build_writes_privacy_page_for_google_oauth(tmp_path):
    hub.build(tmp_path, "https://x.com/")
    html = (tmp_path / "privacy.html").read_text()
    assert '<link rel="canonical" href="https://x.com/privacy.html">' in html
    assert "YouTube API Services" in html and "policies.google.com/privacy" in html
    assert 'href="privacy.html"' in (tmp_path / "index.html").read_text()


def test_den_page_and_its_quiet_front_page_line(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setattr(hub, "den_data", lambda site_root, now: None)  # only the page and the line under test here
    hub.build(tmp_path, "https://x.com/")
    front = (tmp_path / "index.html").read_text()
    assert 'href="den.html">The Den</a>' in front and 'class="den-tz" href="den.html"' not in front, "no slate, no teaser line"
    den = (tmp_path / "den.html").read_text()
    assert '<link rel="canonical" href="https://x.com/den.html">' in den and 'aria-current="page"><b>The Den</b>' in den
    embed = (tmp_path / "embed" / "den.html").read_text()
    assert 'href="https://x.com/den.html?ref=embed" target="_top"' in embed and "../den/slate-" in embed, "frameable Den widget"
    today = datetime.now(timezone.utc).astimezone(hub.ET).strftime("%Y-%m-%d")
    (tmp_path / "den").mkdir()

    def side(i, ed):
        return {"key": f"t{i}", "id": str(i), "short": f"T{i}", "abbr": f"T{i}", "edition": ed}
    (tmp_path / "den" / f"slate-{today}.json").write_text(json.dumps({"date": today, "games": [
        {"id": "g1", "home": side(1, "mac"), "away": side(2, None)}, {"id": "g2", "home": side(3, "horizon"), "away": side(1, "mac")}]}))
    hub.build(tmp_path, "https://x.com/")
    assert '<em>2</em><b>Bricksanity</b><span class="lab">The Den · teams eligible tonight' in (tmp_path / "index.html").read_text()


def test_margin_reads_the_headline_score():
    from mac import hub
    assert hub._margin("FGCU rolled past Abraham Baldwin Agricultural 99-31") == 68
    assert hub._margin("Belmont beat Furman 72-62") == 10
    assert hub._margin("Weekly preview") == 0


def test_newyear_film_comes_down_jan_2():
    from datetime import datetime
    at = datetime.fromisoformat
    assert hub.newyear_until(at("2026-12-31T20:30:00-05:00")) == int(at("2027-01-02T06:00:00-05:00").timestamp() * 1000)
    assert hub.newyear_until(at("2027-01-01T23:59:00-05:00"))
    assert hub.newyear_until(at("2027-01-02T06:00:00-05:00")) is None


def test_weave_leads_until_noon_the_next_day(tmp_path):
    from datetime import datetime, timezone
    f = tmp_path / "weave.json"
    f.write_text(json.dumps({"shows": [{"aired": "2026-11-16", "youtube": "abc", "title": "Pilot"}]}))
    at = lambda s: datetime.fromisoformat(s).astimezone(timezone.utc)  # noqa: E731
    assert hub.weave_billing(at("2026-11-16T23:40:00-05:00"), f)["youtube"] == "abc"
    assert hub.weave_billing(at("2026-11-17T11:58:00-05:00"), f)["until"].startswith("2026-11-17T11:59")
    assert hub.weave_billing(at("2026-11-17T11:59:00-05:00"), f) is None
    assert hub.weave_billing(at("2026-11-16T12:00:00-05:00"), f)["youtube"] == "abc"
    assert hub.weave_billing(at("2026-11-15T23:00:00-05:00"), f) is None
    assert hub.weave_billing(at("2026-11-16T23:00:00-05:00"), tmp_path / "missing.json") is None


def _night_site(tmp_path):
    akron = ALL["mac"].teams[0].espn_id
    ohio = next(t.espn_id for t in ALL["mac"].teams if t.key == "ohio")
    (tmp_path / "games").mkdir()
    y = _g("1", akron, "99990", True, date="2026-11-18T00:00Z")  # last night, 7 PM ET
    live = _g("2", "99991", "99992", False, live=True, detail="2nd - 8:12", date="2026-11-19T00:00Z")
    soon = _g("3", ohio, "99993", False, date="2026-11-19T01:00Z")
    late = _g("4", "99994", "99995", False, date="2026-11-19T03:00Z")
    (tmp_path / "data.json").write_text(json.dumps({"recent": [y], "upcoming": [soon, late], "tonight": [live, soon, late]}))
    return tmp_path


def test_game_night_puts_tonight_on_main_not_yesterdays_finals(tmp_path):
    from datetime import datetime, timezone
    site = _night_site(tmp_path)
    eds = [e for lg in ALL.values() if (e := hub.edition(lg, site))]
    now = datetime(2026, 11, 19, 0, 30, tzinfo=timezone.utc)  # 7:30 PM ET
    n = hub.game_night(eds, now)
    assert n and [g["game_id"] for g in n["games"]] == ["2", "3", "4"], "live first, then Ohio, then the rest; last night's final left out"
    assert n["live"] == 1 and n["left"] == 2
    # Morning: nothing live, before noon -> last night's finals lead again.
    assert hub.game_night(eds, datetime(2026, 11, 19, 14, tzinfo=timezone.utc)) is None
    # 12:30 AM ET with a West Coast game still live: still last night's slate.
    for e in eds:
        for g in e["night"]:
            g["live"] = g["game_id"] == "4"
    late = hub.game_night(eds, datetime(2026, 11, 19, 5, 30, tzinfo=timezone.utc))
    assert late and late["games"][0]["game_id"] == "4"
    for e in eds:
        for g in e["night"]:
            g["live"], g["completed"] = False, True
    assert hub.game_night(eds, datetime(2026, 11, 19, 6, 30, tzinfo=timezone.utc)) is None, "all final after midnight: recaps lead"


def test_game_night_fills_the_scores_ribbon(tmp_path):
    from datetime import datetime, timezone
    site = _night_site(tmp_path)
    with patch.object(hub, "datetime", wraps=datetime) as dt:
        dt.now.return_value = datetime(2026, 11, 19, 0, 30, tzinfo=timezone.utc)
        hub.build(site, "https://x.com/")
    html = (site / "index.html").read_text()
    assert 'id="h-night"' in html and "Tonight's games" in html and "1 live" in html
    rib = html[html.index('class="rib"'):html.index('<main')]
    assert rib.count('class="g') == 3 and 'class="g is-live"' in rib, "tonight's three games, each a link, last night's final left out"


def test_a_contributor_short_link_opens_their_desk(tmp_path):
    from mac import hub
    made = hub.desk_links(tmp_path, [{"name": "Pat Writer", "desk_link": "pat", "edition": "metro"}, {"name": "No Link"}])
    page = (tmp_path / "pat" / "index.html").read_text()
    assert made == ["pat"] and 'url=/metro/desk.html?by=Pat%20Writer' in page and "noindex" in page


def test_front_pin_takes_newest_live_pin(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from mac import hub, notes
    monkeypatch.setattr(notes, "NOTES_DIR", tmp_path)
    (tmp_path / "2026-11-21-0900.md").write_text("---\nkind: arena\ntitle: Old pin\ndate: 2026-11-21\npin: 24\n---\nOlder words.\n")
    (tmp_path / "2026-11-21-1100.md").write_text("---\nkind: arena\ntitle: The bus to Wolstein\ndate: 2026-11-21\nformat: article\npin: 12\n---\nWe rode the 55.\n")
    (tmp_path / "2026-11-20-1100.md").write_text("---\nkind: arena\ntitle: Expired\ndate: 2026-11-20\npin: 12\n---\nGone.\n")
    now = datetime(2026, 11, 21, 18, 0, tzinfo=timezone.utc)
    pin = hub.front_pin(tmp_path, now)
    assert pin["title"] == "The bus to Wolstein" and pin["article"] and pin["href"].endswith("articles/2026-11-21-1100.html")
    later = datetime(2026, 11, 22, 5, 0, tzinfo=timezone.utc)  # the article's 12 hours are up; the 24-hour pin still holds
    assert hub.front_pin(tmp_path, later)["title"] == "Old pin"
    assert hub.front_pin(tmp_path, datetime(2026, 11, 23, tzinfo=timezone.utc)) is None


def test_game_links_point_at_the_owning_editions_game_page_then_the_tv_listing(tmp_path, monkeypatch):
    """Tops and Bottoms, the Den and Crunch Time link a game by id: its page in the first edition that has one,
    else that edition's TV row. Prep sheets (<id>-notes.html) are never the link."""
    (tmp_path / "games").mkdir(); (tmp_path / "horizon" / "games").mkdir(parents=True)
    (tmp_path / "games" / "1.html").write_text("x"); (tmp_path / "horizon" / "games" / "1.html").write_text("x")
    (tmp_path / "horizon" / "games" / "2.html").write_text("x"); (tmp_path / "horizon" / "games" / "2-notes.html").write_text("x")
    sched = tmp_path / "hz-data"; sched.mkdir()
    (sched / "schedule.json").write_text(json.dumps({"games": [{"game_id": "2"}, {"game_id": "3"}]}))
    hz = ALL["horizon"]
    monkeypatch.setattr(type(hz), "data_dir", property(lambda self: sched if self.key == "horizon" else tmp_path / "none"))
    links = hub.game_links(tmp_path)
    assert links["1"] == "games/1.html", "the MAC copy, first in LEAGUES order"
    assert links["2"] == "horizon/games/2.html"
    assert links["3"] == "horizon/tv.html#g3"
    assert "2-notes" not in links


def test_tops_page_links_each_pick_to_its_game(tmp_path):
    from datetime import datetime, timezone
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from mac import tops
    from mac.config import TEMPLATES_DIR
    d = tmp_path / "tops"; d.mkdir()
    pick = {"kind": "total", "game": "401", "tip": "2026-11-24T02:00Z", "matchup": "VCU Rams vs. Providence Friars",
            "side": "under", "line": 154.5, "label": "Under 154.5", "why": "x", "result": "win", "final": "66-72"}
    for day in ("2026-11-23", "2026-11-24"):
        (d / f"{day}.json").write_text(json.dumps({"date": day, "board": 1, "picks": {"merv": [dict(pick)]},
                                                   "column": {"byline": "merv", "by": "Merv Crutch", "head": "h", "paras": [], "lines": [], "close": ""}}))
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    env.globals["game_link"] = {"401": "a10/games/401.html"}
    now = datetime(2026, 11, 24, 20, tzinfo=timezone.utc)
    html = env.get_template("tops.html").render(eds=[], names="", base="https://x.com/", season="", noindex=True,
                                                today_label="", built="", **tops.page_context(now, d))
    assert html.count('href="a10/games/401.html">VCU Rams vs. Providence Friars</a>') == 2, "today's card and the past night's slip"


def test_front_rotation_and_find_index(tmp_path):
    from datetime import datetime, timezone
    now = datetime(2026, 12, 4, 5, tzinfo=timezone.utc)
    lead = {"title": "Akron beat Toledo 70-60", "href": "games/7.html", "kind": "recap", "league": "MAC", "age": "1h ago", "photo": "", "clip": "", "dek": "d", "fs": {"why": "Upset"}}
    note = {"title": "From the gym", "href": "notes.html#n-1", "photo": "photos/a.jpg", "published": "2026-12-03T20:00:00-05:00", "date_label": "Dec 3", "league": ""}
    home = [{"short": "Ohio", "last": "L 82-85 vs. Toledo", "last_href": "games/9.html", "league": "MAC"}]
    rot = hub.front_rotation(None, lead, home, [note], now)
    assert [r["label"] for r in rot] == ["Fieldhouse Notes", "Upset", "Home desk"], "a fresh note with a photo leads a photo-less recap"
    old = hub.front_rotation(None, lead, home, [{**note, "published": "2026-11-20T20:00:00-05:00"}], now)
    assert [r["label"] for r in old] == ["Upset", "Fieldhouse Notes", "Home desk"], "his posts sit right after the lead"
    pin = {"label": "Article", "title": "Pinned", "href": "articles/x.html", "league": "", "photo": "", "dek": "", "author": "M", "until_ms": 1, "article": True}
    assert hub.front_rotation(pin, lead, home, [], now)[0]["title"] == "Pinned"
    assert hub.splitscore("Akron beat Toledo 70-60") == ("Akron beat Toledo", "70-60")
    (tmp_path / "search.json").write_text(json.dumps({"items": [{"k": "Player", "t": "Pat Guard", "u": "players/pat-1.html"}, {"k": "Game", "t": "x", "u": "g"}]}))
    eds = [{"key": "mac", "name": ALL["mac"].name, "short": "MAC", "href": "mac/index.html", "n_teams": 13, "region": "r"}]
    hub.find_index(tmp_path, eds)
    items = json.loads((tmp_path / "find.json").read_text())["items"]
    kinds = {i["k"] for i in items}
    assert {"Conference", "Team", "Player"} <= kinds and "Game" not in kinds
    assert any(i["k"] == "Team" and "zips" in i.get("h", "") for i in items), "nicknames are searchable"


def test_tags_find_people_teams_and_conference(tmp_path):
    """Fieldhouse Notes are tagged from their own words: a coach by name, a team by its short name inside its
    own conference, and never a state after a comma ("Athens, Ohio")."""
    from mac import storytags as tags
    meta = {"title": "Potty Mouthed Martin Out at UMass", "ref": "/teams/umass.html | Massachusetts Minutemen", "tags": "Coaching changes"}
    body = "Frank Martin has been relieved of his duties at UMass. The Minutemen lost to Eastern Michigan. Filed from Athens, Ohio."
    got = {t["name"]: t for t in tags.detect(meta, body, "mac", tmp_path)}
    assert got["Frank Martin"]["kind"] == "Coach" and got["Frank Martin"]["href"] == "teams/umass.html"
    assert "Massachusetts Minutemen" in got and "Eastern Michigan Eagles" in got
    assert "Ohio Bobcats" not in got
    assert got["Coaching changes"]["kind"] == "Topic" and "Mid-American Conference" in got
    assert [t["kind"] for t in got.values()][0] == "Coach"  # people lead


def test_note_without_league_files_with_its_teams_conference():
    from mac import notes
    meta, _ = notes.parse("---\nteam: st-thomas\ntitle: x\n---\n\nbody")
    assert meta["league"] == "summit"
    assert notes.parse("---\nteam: akron\n---\n\nb")[0]["league"] == "mac"
    assert "league" not in notes.parse("---\ntitle: x\n---\n\nb")[0]
    assert notes.parse("---\nleague: mac\nteam: st-thomas\n---\n\nb")[0]["league"] == "mac"


def test_front_rotation_big_brick_leads_while_fresh():
    from datetime import datetime, timezone
    rot = hub.front_rotation(None, None, [], [], datetime(2026, 12, 6, tzinfo=timezone.utc),
                             brick={"title": "Nobody's Home", "href": "bigbrick.html", "photo": "p.jpg", "dek": ""})
    assert rot[0]["label"] == "The Big Brick" and rot[0]["href"] == "bigbrick.html"


def test_reader_desk_data_has_every_team_with_town_and_watch_rank(tmp_path):
    """Make your home desk (Dec 6 2026): site/desk.json carries each team's desk row, its town and its watch rank."""
    from mac import frontscore
    from mac.config import LEAGUES
    g = {"game_id": "1", "date": "2026-12-05T23:00Z", "completed": True, "status": "STATUS_FINAL",
         "home": {"key": "toledo", "score": 80, "name": "Toledo"}, "away": {"key": "akron", "score": 70, "name": "Akron"}}
    scorer = frontscore.Scorer(games={"1": g}, ratings={"teams": []}, spreads=lambda d: [])
    n = hub.desk_data(scorer, "2026-12-06", tmp_path, [{"key": "toledo", "rank": 12}])
    d = json.loads((tmp_path / "desk.json").read_text())
    assert n == sum(len(lg.teams) for lg in LEAGUES.values()) == len(d["teams"])
    tol = next(t for t in d["teams"] if t["k"] == "toledo")
    assert tol["w"] == 12 and tol["l"].startswith("W 80-70") and len(tol["ll"]) == 2
    assert all("ll" in t for t in d["teams"]), "every school has a spot on the map for 'teams near mine'"


def test_marquee_letter_board_rows():
    g = lambda **k: {"away_name": "Kent State", "home_name": "Ohio", "href": "mac/games/1.html", "league": "MAC", "when": "Fri 7 PM", "tv": "ESPN+", **k}  # noqa: E731
    rib = {"games": [g(live=True, away_score=40, home_score=44), g(), g(completed=True, away_score=70, home_score=61),
                     g(away_name="South Carolina State", home_name="Northern Kentucky")]}
    m = hub.marquee({"n": 4, "live": 1, "left": 2}, rib, [{"href": "morning/2026-12-11.html", "no": 3}])
    assert m["head"] == "Tonight · 4 games" and m["head_more"] == "1 live" and len(m["rows"]) == 3
    assert m["rows"][0] == {"lead": "Live", "live": True, "href": "mac/games/1.html", "text": "Ohio 44, Kent State 40", "more": "MAC", "fit": "",
                            "final": False, "gid": "", "t": "", "away": "Kent State", "home": "Ohio"}
    assert m["rows"][2]["final"] and m["chase"] == "", "live rows carry what the browser needs to flip a score in"
    up = [{"href": "mac/games/9.html", "fs": {"upset": 30.0, "day": "2026-12-11"}}, {"href": "x", "fs": {"upset": 40.0, "day": "2026-12-01"}}]
    assert hub.chase_key(up, "2026-12-12") == hub.frontscore.game_id("mac/games/9.html") and hub.chase_key(up[1:], "2026-12-12") == ""
    assert m["rows"][1]["lead"] == "7 PM" and m["rows"][1]["text"] == "Kent State at Ohio" and m["rows"][1]["more"] == "ESPN+"
    assert m["rows"][2]["lead"] == "Final" and m["rows"][2]["text"] == "Kent State 70, Ohio 61"
    assert m["show"]["href"] == "morning/2026-12-11.html"
    long = hub.marquee({"n": 1, "left": 1}, {"games": rib["games"][3:]}, [])
    assert long["rows"][0]["fit"] == "xl" and long["rows"][0]["more"] == "" and long["show"] is None
    assert hub.marquee(None, None, []) is None
    # The fifth line and the morning board (Matthew, Dec 15 2026): one story line, and two finals then today's biggest tip.
    st = hub.marquee(None, None, [], story={"href": "a.html", "label": "Fieldhouse Notes", "title": "David vs. Goliath: High Point and the Road to Baton Rouge"})
    assert st["story"]["lead"] == "Note" and st["story"]["text"].endswith("\u2026") and len(st["story"]["text"]) <= hub.BOARD_STORY + 1
    fin = [g(completed=True, away_score=70, home_score=61, href=f"f{i}.html") for i in range(3)]
    am = hub.marquee(None, {"games": fin + [g(href="up.html")]}, [])
    assert [r["lead"] for r in am["rows"]] == ["Final", "Final", "7 PM"] and am["rows"][2]["href"] == "up.html" and am["story"] is None
    assert hub.GAME_NIGHT_FROM == 10


def test_main_event_tops_the_marquee(tmp_path, monkeypatch):
    import json
    from mac import hub
    g = lambda i, a, h, **k: {"game_id": str(i), "away_name": a, "home_name": h, "href": f"g/{i}.html", "when": "Fri 7 PM ET", "date": "t", **k}  # noqa: E731
    games = [g(1, "Akron", "Kent State", live=True, away_score=3, home_score=2), g(2, "Ohio", "Toledo"),
             g(3, "Ball State", "Miami"), g(4, "High Point", "LSU", tv="SECN")]
    night = {"n": 4, "live": 1, "left": 3}
    plain = hub.marquee(night, {"games": games}, [])
    assert [r["gid"] for r in plain["rows"]] == ["1", "2", "3"] and not any(r.get("main") for r in plain["rows"])
    m = hub.marquee(night, {"games": games}, [], main={"day": "2026-12-18", "teams": ["High Point", "LSU"]})
    assert [r["gid"] for r in m["rows"]] == ["4", "1", "2"]
    assert m["rows"][0]["main"] and m["rows"][0]["more"] == "Main event" and m["rows"][0]["text"] == "High Point at LSU"
    assert hub.main_event(games, {"teams": ["LSU", "High Point"]})["game_id"] == "4"
    assert hub.main_event(games[:3], {"teams": ["High Point", "LSU"]}) is None
    f = tmp_path / "main_event.json"
    f.write_text(json.dumps({"day": "2026-12-18", "teams": ["High Point", "LSU"]}))
    monkeypatch.setattr(hub, "MAIN_EVENT", f)
    assert hub.load_main_event("2026-12-18") and hub.load_main_event("2026-12-19")
    assert hub.load_main_event("2026-12-20") is None and hub.load_main_event("2026-12-17") is None


def test_site_picks_a_main_event_and_the_desk_overrules(tmp_path, monkeypatch):
    import json
    from mac import hub
    g = lambda i, a, h, keys, tv="", **k: {"game_id": str(i), "away_name": a, "home_name": h, "href": f"g/{i}.html", "keys": keys,  # noqa: E731
                                           "tv": tv, "when": "Fri 7 PM ET", "date": "2026-12-19T00:00Z", **k}
    ranks = {"hp": 60, "akron": 50, "kent": 90, "x": 300, "y": 280}
    games = [g(1, "X", "Y", ["x", "y"]), g(2, "Akron", "Kent State", ["akron", "kent"], "ESPN+"),
             g(3, "High Point", "LSU", ["hp"], "SECN"), g(4, "X", "Duke", ["x"], "ESPN")]
    assert hub.pick_main_event(games, ranks)["game_id"] == "3"  # a good team of ours on a power floor
    assert hub.pick_main_event(games[:2] + games[3:], ranks)["game_id"] == "2"  # else our best pairing, not a 300 on ESPN
    assert hub.pick_main_event(games, {}) is None and hub.pick_main_event([], ranks) is None
    night = {"n": 4, "live": 0, "left": 4}
    auto = hub.marquee(night, {"games": games}, [], ranks=ranks)
    assert auto["rows"][0]["gid"] == "3" and auto["rows"][0]["main"] and auto["rows"][0]["more"] == "Main event"
    his = hub.marquee(night, {"games": games}, [], ranks=ranks, main={"day": "2026-12-18", "game_id": "2"})
    assert his["rows"][0]["gid"] == "2" and his["rows"][0]["main"]
    assert not any(r.get("main") for r in hub.marquee(None, {"games": games}, [], ranks=ranks)["rows"])  # no pick off-night
    f = tmp_path / "main_event.json"
    f.write_text(json.dumps({"day": "2026-12-18", "game_id": "2", "label": "Akron at Kent State"}))
    monkeypatch.setattr(hub, "MAIN_EVENT", f)
    assert hub.load_main_event("2026-12-18")["game_id"] == "2"
