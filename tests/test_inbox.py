import io
import json
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image

from mac import inbox, notes

NOW = datetime(2026, 12, 12, 9, 41, tzinfo=ZoneInfo("America/New_York"))
WNS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def _docx(paras: str, rels: str = "", media: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {WNS}><w:body>{paras}</w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + rels + "</Relationships>")
        for k, v in (media or {}).items():
            z.writestr(k, v)
    return buf.getvalue()


def _p(inner: str, style: str = "", num: bool = False) -> str:
    ppr = ""
    if style or num:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + ("<w:numPr/>" if num else "") + "</w:pPr>"
    return f"<w:p>{ppr}{inner}</w:p>"


def _r(text: str, b: bool = False, i: bool = False) -> str:
    rpr = "<w:rPr>" + ("<w:b/>" if b else "") + ("<w:i/>" if i else "") + "</w:rPr>" if (b or i) else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{text}</w:t></w:r>'


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (2400, 1200), (170, 40, 40)).save(b, "PNG")
    return b.getvalue()


def test_word_file_becomes_an_article_with_its_photo():
    pic = '<w:r><w:drawing><a:blip xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" r:embed="rId9"/></w:drawing></w:r>'
    data = _docx(
        _p(_r("Wolstein goes dark"), style="Heading1") + _p(_r("By Matthew Hagan"))
        + _p(_r("The lights went out at ") + _r("Wolstein Center", b=True) + _r(" on a ") + _r("Tuesday", i=True) + _r(" night."))
        + _p('<w:hyperlink r:id="rId5">' + _r("the NET") + "</w:hyperlink>")
        + _p(_r("First"), num=True) + _p(_r("Second"), num=True) + _p(pic) + _p(_r(" ".join(["word"] * 260))),
        '<Relationship Id="rId5" Target="https://example.com/net" TargetMode="External"/><Relationship Id="rId9" Target="media/image1.png"/>',
        {"word/media/image1.png": _png()})
    text, pics = inbox.docx_to_md(data)
    assert "**Wolstein Center**" in text and "*Tuesday*" in text and "[the NET](https://example.com/net)" in text
    assert "- First\n- Second" in text and len(pics) == 1
    story = inbox.split_story(text, "Matthew Hagan")
    assert story["title"] == "Wolstein goes dark" and story["author"] == ""
    assert story["body"].startswith("The lights went out")


def test_google_docs_html_keeps_bold_italic_links_and_lists():
    src = ('<html><body><b style="font-weight:normal;" id="docs-internal-guid-x"><p dir="ltr"><span style="font-weight:700">Sleeper alert</span></p>'
           '<p><span style="font-weight:400">The Aztecs are </span><span style="font-style:italic">quietly</span><span> good. See </span>'
           '<a href="https://example.com/net"><span>the NET</span></a><span>.</span></p><ul><li><p>Defense</p></li><li><p>Depth</p></li></ul></b></body></html>')
    md = inbox.html_to_md(src)
    assert md == "**Sleeper alert**\n\nThe Aztecs are *quietly* good. See [the NET](https://example.com/net).\n\n- Defense\n- Depth"
    assert inbox.split_story(md, "")["title"] == "Sleeper alert"


def test_first_line_is_a_headline_only_when_it_reads_like_one():
    assert inbox.split_story("Looking for a sleeper?\n\nThe Aztecs.", "")["title"] == ""
    s = inbox.split_story("Zips win a weird one\n\nBy Darin Paintrags\n\nKent State 61, Akron 60.", "Matthew Hagan")
    assert (s["title"], s["author"], s["body"]) == ("Zips win a weird one", "Darin Paintrags", "Kent State 61, Akron 60.")


def test_run_files_updates_and_keeps_front_matter(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "house_editor", lambda: "Matthew Hagan")
    box, nd, ph, led = tmp_path / "in", tmp_path / "notes", tmp_path / "photos", tmp_path / "ledger.json"
    box.mkdir()
    (box / "Zips.txt").write_text("Zips win a weird one\r\n\r\nKent State 61, Akron 60.\r\n")
    (box / "~$Zips.docx").write_bytes(b"lock")
    (box / "Written.md").write_text("---\nkind: arena\ngame: 401812345\ndate: 2026-12-11\n---\nAs written.\n")
    done = inbox.run(box, nd, ph, led, NOW)
    assert len(done) == 2
    zips = nd / "2026-12-12-zips-win-a-weird-one-0941.md"
    meta, body = notes.parse(zips.read_text())
    assert meta["title"] == "Zips win a weird one" and meta["kind"] == "computer" and body == "Kent State 61, Akron 60."
    assert "format" not in meta
    written = [p for p in done if "written" in p][0]
    assert open(written).read().startswith("---\nkind: arena\ngame: 401812345")
    assert not (box / "Zips.txt").exists() and not (box / "Written.md").exists()
    # saving the same file again updates the same dispatch
    (box / "Zips.txt").write_text("Zips win a weird one\n\nKent State 61, Akron 60, in overtime.\n")
    inbox.run(box, nd, ph, led, NOW.replace(hour=10, minute=5))
    assert notes.parse(zips.read_text())[1] == "Kent State 61, Akron 60, in overtime."
    assert len(list(nd.glob("*.md"))) == 2
    assert json.loads(led.read_text())["zips.txt"]["stem"] == zips.stem


def test_run_saves_word_photos_small_and_as_jpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "house_editor", lambda: "Matthew Hagan")
    box = tmp_path / "in"
    box.mkdir()
    pic = '<w:r><w:drawing><a:blip xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" r:embed="rId9"/></w:drawing></w:r>'
    (box / "Story.docx").write_bytes(_docx(_p(_r("Big night")) + _p(_r("Words here.")) + _p(pic),
                                           '<Relationship Id="rId9" Target="media/image1.png"/>', {"word/media/image1.png": _png()}))
    done = inbox.run(box, tmp_path / "n", tmp_path / "p", tmp_path / "l.json", NOW)
    meta, _ = notes.parse(open(done[0]).read())
    name = meta["photo"]
    im = Image.open(tmp_path / "p" / name)
    assert name.endswith("-1.jpg") and im.format == "JPEG" and max(im.size) == 1600


def test_pdf_becomes_paragraphs_with_a_headline(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "house_editor", lambda: "Matthew Hagan")
    from pathlib import Path
    box = tmp_path / "in"
    box.mkdir()
    (box / "Wolstein.pdf").write_bytes((Path(__file__).parent / "fixtures" / "story.pdf").read_bytes())
    done = inbox.run(box, tmp_path / "n", tmp_path / "p", tmp_path / "l.json", NOW)
    meta, body = notes.parse(open(done[0]).read())
    assert meta["title"] == "Wolstein goes dark"
    paras = body.split("\n\n")
    assert len(paras) == 2 and paras[0].startswith("The lights went out") and paras[1].endswith("barely played in November.")


def test_headline_school_files_with_its_team_and_conference():
    assert inbox.find_team("Saint Peter's, 2022: The Peacock") == "saint-peters"
    assert inbox.find_team("", "05 - Saint Peters 2022") == "saint-peters"
    assert inbox.find_team("St. Bonaventure rolls") == "st-bonaventure"
    assert inbox.find_team("Kent State 61, Akron 60") == ""      # two schools: no team
    assert inbox.find_team("The Ohio legislature") == ""         # a state is not the Bobcats
    assert inbox.find_team("Ohio Bobcats roll") == "ohio"
    text = inbox.file_text({"title": "Saint Peter's, 2022", "author": "", "body": "Words."}, "2026-12-12", [], "x.docx")
    meta, _ = notes.parse(text)
    assert meta["team"] == "saint-peters" and meta["league"] == "metro"


def test_refile_to_another_conference_leaves_a_forwarding_page(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "house_editor", lambda: "Matthew Hagan")
    box, nd = tmp_path / "in", tmp_path / "n"
    box.mkdir()
    (box / "Story.txt").write_text("Peacocks and prestige\n\nWords.")
    inbox.run(box, nd, tmp_path / "p", tmp_path / "l.json", NOW)
    (box / "Story.txt").write_text("Saint Peter's, 2022\n\nWords.")
    done = inbox.run(box, nd, tmp_path / "p", tmp_path / "l.json", NOW)
    meta, _ = notes.parse(open(done[0]).read())
    assert meta["league"] == "metro" and meta["moved_from"] == "mac"
    assert notes.editions_for(["notes/dispatches/" + done[0].split("/")[-1]], nd) == {"metro", "mac"}
    stem = done[0].split("/")[-1][:-3]
    assert notes.moved_away(nd) == [(f"notes/{stem}.html", f"https://hardwoodbricks.com/metro/notes/{stem}.html")]


def test_desk_lines_set_game_and_kind_and_leave_the_text():
    story = {"title": "Flashes stay perfect", "author": "",
             "body": "**Game: https://www.espn.com/mens-college-basketball/game/_/gameId/401911051**\nFiled from: arena\n\n"
                     "KENT, Ohio. The game: tight all night."}
    out = inbox.file_text(story, "2026-12-12", [], "gamer.docx")
    assert "kind: arena" in out and "game: 401911051" in out
    assert "gameId" not in out and "Filed from" not in out and "The game: tight all night." in out


def test_two_schools_in_the_headline_find_their_game(monkeypatch):
    monkeypatch.setattr(inbox, "find_game", lambda teams, date: ("401911051", "kent-state") if teams == ["kent-state", "umass"] else ("", ""))
    out = inbox.file_text({"title": "UMass at Kent State", "author": "", "body": "Words."}, "2026-12-12", [], "g.docx")
    assert "game: 401911051" in out and "team: kent-state" in out and "kind: computer" in out
