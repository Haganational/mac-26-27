from pathlib import Path

from mac import recapfeed

BASE = "https://example.test/"


def _site(tmp_path: Path) -> Path:
    (tmp_path / "ivy" / "games").mkdir(parents=True)
    (tmp_path / "ivy" / "games" / "1.html").write_text("<title>Yale vs. Brown basketball: Yale wins 70-60</title>")
    (tmp_path / "ivy" / "games" / "2.html").write_text("<title>Penn vs. Harvard basketball: TV channel</title>")
    (tmp_path / "ivy" / "sitemap.xml").write_text(
        f"<urlset><url><loc>{BASE}ivy/games/1.html</loc><lastmod>2026-12-22T03:00:00Z</lastmod></url>"
        f"<url><loc>{BASE}ivy/games/2.html</loc><lastmod>2026-12-23T03:00:00Z</lastmod></url>"
        f"<url><loc>{BASE}ivy/teams/yale.html</loc><lastmod>2026-12-23T09:00:00Z</lastmod></url>"
        f"<url><loc>{BASE}ivy/games/3-notes.html</loc></url></urlset>")
    (tmp_path / "ivy" / "news-sitemap.xml").write_text("<urlset></urlset>")
    return tmp_path


def test_feed_lists_game_pages_newest_first_and_index_lists_every_sitemap(tmp_path):
    site = _site(tmp_path)
    assert recapfeed.build(site, BASE) == {"feed": 2, "sitemaps": 2}
    feed = (site / "recaps.xml").read_text()
    assert feed.index("ivy/games/2.html") < feed.index("ivy/games/1.html")
    assert "teams/yale" not in feed and 'rel="hub"' in feed
    assert "ivy/news-sitemap.xml" in (site / "sitemap-index.xml").read_text()


def test_ping_waits_one_run_then_announces_once(tmp_path, monkeypatch):
    site = _site(tmp_path)
    recapfeed.build(site, BASE)
    monkeypatch.setattr(recapfeed, "STATE", tmp_path / "state" / "ping.json")
    monkeypatch.setattr(recapfeed, "SITE_NOINDEX", False)
    sent = []

    class Ok:
        status_code = 204

    def post(url, data, timeout):
        sent.append(data["hub.url"])
        return Ok()

    recapfeed.ping(site, BASE, post)
    assert sent == []  # this build is not live yet
    recapfeed.ping(site, BASE, post)
    recapfeed.ping(site, BASE, post)
    assert sent == [BASE + "recaps.xml"]


def test_recap_date_moves_only_when_its_words_change():
    from datetime import datetime, timezone

    from mac import gamer
    seen, pub = {}, "2026-11-27T22:02:45Z"
    now = datetime(2026, 12, 28, 14, tzinfo=timezone.utc)
    gm = {"headline": "Butler rolls", "paragraphs": ["One."]}
    assert gamer.changed(seen, "1", gm, pub, now) == pub
    assert gamer.changed(seen, "1", gm, pub, now) == pub
    gm["paragraphs"] = ["Two."]
    assert gamer.changed(seen, "1", gm, pub, now) == "2026-12-28T14:00:00Z"
