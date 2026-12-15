"""Anchor Cards: every anchor with a portrait gets one numbered card, and the 27 conferences all have cards."""
from jinja2 import Environment, FileSystemLoader, select_autoescape

from mac import tradecards
from mac.config import TEMPLATES_DIR
from mac.leagues import ALL


def test_trim_keeps_whole_sentences():
    text = "One short line. " * 40
    out = tradecards.trim(text, 60)
    assert len(out) <= 60 and out.endswith(".")
    assert tradecards.trim("Short.") == "Short."


def test_deck_numbers_every_card_once_in_binder_order():
    rows = tradecards.deck()
    assert rows, "no anchors with portraits"
    assert [r["no"] for r in rows] == list(range(1, len(rows) + 1))
    assert len({r["k"] for r in rows}) == len(rows)
    order = [r["lg"] for r in rows]
    shorts = {lg.key: lg.short.lower() for lg in ALL.values()}
    assert [shorts[k] for k in order] == sorted(shorts[k] for k in order)
    for r in rows:
        assert r["n"] and r["s"] and r["c"].startswith("#") and len(r["bio"]) <= tradecards.BIO_MAX


def test_every_conference_has_a_card():
    rows = tradecards.deck()
    confs = tradecards.conferences(rows)
    assert len(confs) == len(ALL)
    assert sum(c["n"] for c in confs) == len(rows)


def test_page_renders(tmp_path):
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    env.globals.update(house_slips=[], sponsor=None, search={})
    eds = [{"key": lg.key, "short": lg.short, "name": lg.name, "href": lg.path or "./", "prefix": lg.path} for lg in ALL.values()]
    n = tradecards.build(env, tmp_path, eds=eds, names="", base="https://example.com/", season="2026-27", noindex=True, disclosure="AI personas.")
    html = (tmp_path / "cards.html").read_text()
    assert n == len(tradecards.deck())
    assert 'id="cards-data"' in html and "Golden Brick" in html and "</script" not in html.split('id="cards-data">')[1].split("</script>")[0]
