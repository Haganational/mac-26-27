import json

from mac import access

PAGE = """<html><body><header>top</header><main id="main"><h1>Odds</h1><table id="t">secret line -3.5</table></main>
<footer>foot</footer><script id="data" type="application/json">{"route": "secret-miles"}</script><script>window.x = 1;</script><script src="static/nav.js" defer></script></body></html>"""

HOME = """<main id="main"><details class="bestplay">
  <summary><span class="bp-tease">KENT at AKR · <b>3 pts</b></span></summary>
  <div class="bp-body">
    <span class="bp-pick"><b>KENT +4.5</b></span>
  </div>
</details><script id="data" type="application/json">{"best_play": {"matchup": "KENT at AKR", "edge": 3, "pick": "KENT +4.5", "price": -110, "books": ["DK"], "model": 1.5, "odds_event_id": "x"}}</script></main>"""


def test_lock_page_hides_body_and_scripts():
    s = access.Sealer(["bricks", "matthew"], salt=b"0" * 16)
    out = access.lock_page(PAGE, s)
    assert "secret line" not in out and "window.x" not in out and "secret-miles" not in out
    assert "Step into the Data Center" in out and all(e in out for e in access.REQUEST_EMAILS) and "under 21" in out
    assert 'src="static/nav.js"' in out and "<footer>foot</footer>" in out
    blob = out.split('class="hb-sealed">')[1].split("</script>")[0]
    p = json.loads(access.open_blob(blob, "matthew"))
    assert json.loads(access.open_blob(blob, "bricks")) == p
    assert "secret line -3.5" in p["html"] and "secret-miles" in p["html"] and p["scripts"] == ["window.x = 1;"]


def test_wrong_code_cannot_open():
    blob = access.Sealer(["bricks", "matthew"], salt=b"1" * 16).seal("hi")
    try:
        access.open_blob(blob, "nope")
    except Exception:
        return
    raise AssertionError("opened with the wrong code")


def test_best_play_sealed_teaser_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "bricks")
    (tmp_path / "index.html").write_text(HOME)
    (tmp_path / "odds.html").write_text(PAGE)
    (tmp_path / "data.json").write_text(json.dumps({"best_play": {"matchup": "KENT at AKR", "pick": "KENT +4.5", "edge": 3}}))
    assert access.lock_site(tmp_path) == 2
    home = (tmp_path / "index.html").read_text()
    assert "KENT +4.5" not in home and "KENT at AKR" in home and "-110" not in home
    assert "KENT +4.5" not in (tmp_path / "data.json").read_text()


def test_no_code_no_change(tmp_path, monkeypatch):
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    (tmp_path / "odds.html").write_text(PAGE)
    assert access.lock_site(tmp_path) == 0
    assert (tmp_path / "odds.html").read_text() == PAGE


def test_codes_parsing(monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "matthew-own\n# press\n  bricks , bricks\n\nbernice-list\n")
    assert access.codes() == ["matthew-own", "bricks", "bernice-list"]


def test_region_locked_with_tease(monkeypatch):
    page = ('<main id="main"><h2>Line movement</h2><!--hb-lock:linemoves--><!--hb-tease--><div class="tease-chart">grey</div><!--/hb-tease-->'
            '<table>DK -3.5</table><script type="application/json" id="hist-data">[1]</script><script>draw();</script><!--/hb-lock--></main>')
    s = access.Sealer(["bricks"], salt=b"2" * 16)
    out = access.lock_regions(page, s)
    assert "DK -3.5" not in out and "draw();" not in out and "grey" in out and "Line movement" in out
    blob = out.split('class="hb-sealed">')[1].split("</script>")[0]
    p = json.loads(access.open_blob(blob, "bricks"))
    assert "DK -3.5" in p["html"] and "hist-data" in p["html"] and p["scripts"] == ["draw();"] and "grey" not in p["html"]


def test_strip_history():
    assert access.strip_best_play({"history": [{"x": 1}]})["history"] == []


def test_daily_gamer_pages_are_locked(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "k1")
    from mac import access
    d = tmp_path / "a10" / "games"
    d.mkdir(parents=True)
    page = ('<html><body><header>The Daily Gamer</header><main id="main"><section id="board">BOARD</section></main>'
            '<script id="gamer-data" type="application/json">{"x":1}</script><script src="g.js"></script>'
            '<script>gamerStart();</script></body></html>')
    (d / "1-gamer.html").write_text(page)
    access.lock_site(tmp_path)
    out = (d / "1-gamer.html").read_text()
    assert "BOARD" not in out and "gamer-data" not in out and "gamerStart" not in out
    assert "Open The Daily Gamer" in out and "hb-sealed" in out and "The Daily Gamer</header>" in out
    blob = out.split('class="hb-sealed">')[1].split("</script>")[0]
    opened = __import__("json").loads(access.open_blob(blob, "k1"))
    assert "BOARD" in opened["html"] and "gamer-data" in opened["html"] and opened["scripts"] == ["gamerStart();"]
