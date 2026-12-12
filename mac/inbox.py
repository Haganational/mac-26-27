"""The HB Outbox (Matthew, Dec 12 2026): stories written anywhere on his PC become Fieldhouse Notes.

A small watcher on his computer (tools/hb-outbox/) uploads any Word, text or Markdown file he saves into the
"HB Outbox" folder on his Desktop to inbox/stories/ here. inbox.yml then runs this: each file becomes a dispatch
in notes/dispatches/ (photos from a Word file go to notes/photos/, resized, EXIF dropped), the uploaded file is
removed, and the dispatch lane republishes the site. Same rules as the desk's "Bring in a story": bold, italics,
links, lists, quotes and subheads come across as Markdown; the first line becomes the headline when it reads like
one; a "By <name>" line is dropped (kept as the byline only when it isn't the masthead editor); 250+ words with a
headline is an original article. A file that already starts with dispatch front matter (--- kind: ...) files as written.

Saving the same file again (same name) updates the same dispatch rather than filing a second one:
inbox/ledger.json maps each file name to the dispatch it became.
"""
from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET_XML
from zoneinfo import ZoneInfo

from . import notes
from .config import ROOT

INBOX = ROOT / "inbox" / "stories"
LEDGER = ROOT / "inbox" / "ledger.json"
ET = ZoneInfo("America/New_York")
EXTS = {".docx", ".pdf", ".txt", ".md", ".markdown", ".html", ".htm"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
ARTICLE_WORDS = 250


# ------------------------------------------------------------------ Markdown tidy (same as desk.html tidyMd)

def wrap(s: str, a: str, b: str) -> str:
    m = re.match(r"^(\s*)([\s\S]*?)(\s*)$", s)
    return m.group(1) + a + m.group(2) + b + m.group(3)


def tidy(s: str) -> str:
    s = s.replace("\r", "").replace(" ", " ")
    s = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in s.split("\n"))
    s = s.replace("****", "")
    s = re.sub(r"\*\*(\s+)\*\*", r"\1", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"(^|\n)(- [^\n]*)\n\n(?=- )", r"\1\2\n", s)
        s = re.sub(r"(^|\n)(\d+\. [^\n]*)\n\n(?=\d+\. )", r"\1\2\n", s)
    return s.strip()


# ------------------------------------------------------------------ Word (.docx)

def docx_to_md(data: bytes) -> tuple[str, list[tuple[str, bytes]]]:
    """Markdown text and the pictures, in order, as (file name, bytes)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    if "word/document.xml" not in names:
        raise ValueError("not a Word .docx file")
    rels: dict[str, tuple[str, bool]] = {}
    if "word/_rels/document.xml.rels" in names:
        for r in ET_XML.fromstring(z.read("word/_rels/document.xml.rels")).iter(PKG_REL + "Relationship"):
            rels[r.get("Id", "")] = (r.get("Target", ""), r.get("TargetMode") == "External")
    root = ET_XML.fromstring(z.read("word/document.xml"))
    parent = {c: p for p in root.iter() for c in p}
    imgs: list[str] = []

    def val(el) -> str:
        return "" if el is None else (el.get(W + "val") or "")

    def on(pr, k: str) -> bool:
        el = None if pr is None else pr.find(W + k)
        return el is not None and val(el).lower() not in ("0", "false", "off", "none")

    def run(r) -> str:
        pr = r.find(W + "rPr")
        t = ""
        for c in r:
            tag = c.tag
            if tag == W + "t":
                t += c.text or ""
            elif tag == W + "tab":
                t += " "
            elif tag in (W + "br", W + "cr"):
                t += "\n"
            elif tag == W + "noBreakHyphen":
                t += "-"
            else:
                for b in c.iter():
                    if b.tag.endswith("}blip") or b.tag.endswith("}imagedata"):
                        rid = b.get(R + "embed") or b.get(R + "id")
                        if rid in rels and not rels[rid][1] and rels[rid][0] not in imgs:
                            imgs.append(rels[rid][0])
        if t.strip():
            if on(pr, "b"):
                t = wrap(t, "**", "**")
            if on(pr, "i"):
                t = wrap(t, "*", "*")
        return t

    def runs(el) -> str:
        s = ""
        for c in el:
            tag = c.tag
            if tag == W + "r":
                s += run(c)
            elif tag == W + "hyperlink":
                href = rels.get(c.get(R + "id") or "", ("", False))[0]
                t = runs(c)
                s += wrap(t, "[", "](" + href + ")") if re.match(r"^https?://", href) and t.strip() else t
            elif tag.split("}")[-1] in ("ins", "smartTag", "sdt", "sdtContent", "fldSimple", "customXml"):
                s += runs(c)
        return s

    out: list[str] = []
    for p in root.iter(W + "p"):
        a, skip = parent.get(p), False
        while a is not None:
            if a.tag.endswith("}Fallback") or a.tag.endswith("}txbxContent"):
                skip = True
                break
            a = parent.get(a)
        if skip:
            continue
        ppr = p.find(W + "pPr")
        style = val(ppr.find(W + "pStyle")) if ppr is not None else ""
        text = runs(p).strip()
        if not text:
            continue
        plain = text.replace("*", "").strip()
        if re.match(r"^(title|heading1)$", style, re.I):
            out.append("# " + plain)
        elif re.match(r"^heading2$", style, re.I):
            out.append("## " + plain)
        elif re.match(r"^heading[3-9]$", style, re.I):
            out.append("### " + plain)
        elif (ppr is not None and ppr.find(W + "numPr") is not None) or re.match(r"^(listparagraph|listbullet)", style, re.I):
            out.append("- " + re.sub(r"\n+", " ", text))
        elif "quote" in style.lower():
            out.append("\n".join("> " + line for line in text.split("\n")))
        else:
            out.append(text)
    pics = []
    for target in imgs:
        path = target.lstrip("/") if target.startswith("/") else "word/" + re.sub(r"^\./", "", target)
        if path in names:
            pics.append((path.rsplit("/", 1)[-1], z.read(path)))
    return tidy("\n\n".join(out)), pics


# ------------------------------------------------------------------ PDF (text only: a PDF keeps no bold or links worth trusting)

def pdf_to_md(data: bytes) -> str:
    """Plain paragraphs from a PDF's text layer. A line ends a paragraph when it ends a sentence and runs well short
    of the page's usual line length, or when the PDF itself leaves a blank line. Scanned PDFs (no text layer) give ""."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    lines: list[str] = []
    for page in reader.pages:
        lines += [ln.rstrip() for ln in (page.extract_text() or "").replace("\r", "").split("\n")]
        lines.append("")
    widths = sorted(len(ln) for ln in lines if ln.strip())
    full = widths[int(len(widths) * 0.8)] if widths else 0
    paras: list[str] = []
    cur = ""
    for ln in lines:
        t = ln.strip()
        if not t:
            if cur:
                paras.append(cur)
            cur = ""
            continue
        if re.fullmatch(r"(page\s*)?\d+(\s*(of|/)\s*\d+)?", t, re.I):  # page numbers
            continue
        if cur.endswith("-") and t[:1].islower():
            cur = cur[:-1] + t
        else:
            cur = (cur + " " + t).strip()
        if re.search(r"[.!?:\"”’)]$", t) and len(t) < 0.8 * full:
            paras.append(cur)
            cur = ""
        elif not paras and not cur.count(" ") >= 12 and len(t) < 0.6 * full and not re.search(r"[.,;]$", t):
            paras.append(cur)  # a short first line with no closing punctuation: the title
            cur = ""
    if cur:
        paras.append(cur)
    out = []
    for p in paras:
        out.append("- " + p[1:].strip() if re.match(r"^[•·▪●]\s*", p) else p)
    return tidy("\n\n".join(out))


# ------------------------------------------------------------------ HTML (a saved web page)

class _Html(HTMLParser):
    BLOCK = {"p", "div", "section", "article", "header", "footer", "main", "table", "tr", "pre", "figure", "figcaption", "dd", "dt"}
    SKIP = {"script", "style", "head", "title", "noscript", "svg", "button", "select", "textarea"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str]] = []  # (tag, closing marker)
        self.out: list[str] = []
        self.skip = 0
        self.lists: list[list] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        st = (a.get("style") or "").lower().replace(" ", "")
        if tag in self.SKIP or "mso-list:ignore" in st or "display:none" in st:
            if tag not in ("br", "img", "input", "meta", "link"):
                self.skip += 1
                self.stack.append((tag, "\x00skip"))
            return
        if self.skip:
            return
        close = ""
        if tag == "br":
            self.out.append("\n")
            return
        if tag in ("img", "meta", "link", "input", "hr"):
            return
        if re.match(r"^h[1-6]$", tag):
            self.out.append("\n\n" + "#" * min(3, int(tag[1])) + " ")
            close = "\n\n"
        elif tag in ("ul", "ol"):
            self.lists.append([tag == "ol", 0])
            self.out.append("\n\n")
            close = "\n\n"
        elif tag == "li":
            lst = self.lists[-1] if self.lists else [False, 0]
            lst[1] += 1
            self.out.append("\n" + (f"{lst[1]}. " if lst[0] else "- "))
            close = "\n"
        elif tag == "blockquote":
            self.out.append("\n\n\x01")
            close = "\x02\n\n"
        elif tag == "a":
            href = a.get("href") or ""
            if re.match(r"^https?://", href):
                self.out.append("\x03")
                close = "\x04" + href + "\x04"
        elif tag == "p" and "msolistparagraph" in (a.get("class") or "").lower():
            self.out.append("\n- ")
            close = "\n"
        else:
            bold = (tag in ("b", "strong") and not re.search(r"font-weight:(normal|[1-4]00)", st)) or re.search(r"font-weight:(bold|[6-9]00)", st)
            ital = (tag in ("i", "em") and "font-style:normal" not in st) or "font-style:italic" in st
            if bold or ital:
                mk = ("**" if bold else "") + ("*" if ital else "")
                self.out.append("\x05" + mk + "\x06")
                close = "\x07" + mk + "\x08"
            if tag in self.BLOCK and not any(t == "li" for t, _ in self.stack):
                self.out.append("\n\n")
                close += "\n\n"
            elif tag in ("td", "th"):
                close += " "
        self.stack.append((tag, close))

    def handle_endtag(self, tag):
        if tag in ("ul", "ol") and self.lists and not self.skip:
            self.lists.pop()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for t, close in reversed(self.stack[i:]):
                    if close == "\x00skip":
                        self.skip -= 1
                    elif not self.skip:
                        self.out.append(close)
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_md(src: str) -> str:
    p = _Html()
    p.feed(src)
    p.close()
    s = "".join(p.out)
    # links: \x03 text \x04 href ... close marker carries the href; rebuild [text](href)
    s = re.sub(r"\x03([^\x03\x04]*)\x04(https?://[^\x04]*)\x04",
               lambda m: wrap(m.group(1), "[", "](" + m.group(2) + ")") if m.group(1).strip() else m.group(1), s)
    s = s.replace("\x03", "").replace("\x04", "")
    # bold / italic spans: drop empty ones, keep whitespace outside the markers
    s = re.sub(r"\x05([*]+)\x06([^\x05\x07]*)\x07\1\x08",
               lambda m: wrap(m.group(2), m.group(1), m.group(1)) if m.group(2).strip() else m.group(2), s)
    s = re.sub(r"[\x05\x07][*]*[\x06\x08]", "", s)
    # blockquotes
    s = re.sub(r"\x01([\s\S]*?)\x02", lambda m: "\n".join("> " + ln for ln in tidy(m.group(1)).split("\n") if ln), s)
    s = re.sub(r"(?m)^(#{1,3} )(.*)$", lambda m: m.group(1) + m.group(2).replace("*", "").strip(), s)
    return tidy(s)


# ------------------------------------------------------------------ the story

def split_story(text: str, editor: str) -> dict[str, str]:
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    title = author = ""
    if len(blocks) > 1:
        first = blocks[0].strip()
        h = re.match(r"^#{1,3}\s+(.+)$", first)
        b = re.match(r"^\*\*([^*\n]+)\*\*$", first)
        if h and "\n" not in first:
            title = h.group(1)
        elif b:
            title = b.group(1)
        elif "\n" not in first and len(first) <= 90 and not re.search(r"[.!?:;,\"”)]$", first) and not re.match(r"^[-*>\d]", first):
            title = first
        if title:
            blocks.pop(0)
    by = re.match(r"^by\s+([^\n]{2,60})$", (blocks[0] if blocks else "").strip().replace("*", ""), re.I)
    if by and len(blocks) > 1:
        blocks.pop(0)
        name = by.group(1).strip()
        if name.lower() != (editor or "").lower():
            author = name
    return {"title": title.replace("*", "").strip(), "author": author, "body": "\n\n".join(blocks).strip()}


def _fold(s: str) -> str:
    s = s.lower().replace("’", "'").replace("'", "")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\bst\b", "saint", s)
    return f" {' '.join(s.split())} "


_NAMES: list[tuple[str, str]] = []
# A school whose short name is just a state ("Ohio", "Hawaii") counts only by its full name ("Ohio Bobcats"):
# "The Ohio legislature" is not a Bobcats story.
_STATES = {"alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida",
           "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
           "maryland", "massachusetts", "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska",
           "nevada", "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio",
           "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota", "tennessee", "texas",
           "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming"}


def find_team(*texts: str) -> str:
    """The one school a headline (or file name) names, by its short or full name: "Saint Peter's, 2022" -> saint-peters.
    Longest name wins ("Ohio State" over "Ohio"); two different schools, or none, gives "" (filed with no team)."""
    if not _NAMES:
        from .config import LEAGUES
        seen: dict[str, str] = {}
        for lg in LEAGUES.values():
            for t in lg.teams:
                for n in (t.short, t.name):
                    if _fold(n).strip() not in _STATES:
                        seen.setdefault(_fold(n), t.key)
        _NAMES.extend(sorted(seen.items(), key=lambda kv: -len(kv[0])))
    for text in texts:
        hits = find_teams(text)
        if len(hits) == 1:
            return hits.pop()
        if hits:
            return ""
    return ""


def find_teams(text: str) -> set[str]:
    """Every school one text names (see find_team)."""
    if not _NAMES:
        find_team("")
    hay, hits = _fold(text or ""), set()
    for name, key in _NAMES:
        if name in hay:
            hits.add(key)
            hay = hay.replace(name, " ")
    return hits


def slugify(s: str, words: int = 5) -> str:
    w = re.sub(r"[^a-z0-9]+", " ", s.lower()).split()
    return "-".join(w[:words])[:48].strip("-")


def save_photo(data: bytes, stem: str, n: int, photos_dir: Path) -> str | None:
    """Resize to 1600 px and re-encode as JPEG (drops EXIF, GPS included). None for formats Pillow can't read (EMF/WMF)."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    if im.mode not in ("RGB", "L"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    im.thumbnail((1600, 1600))
    name = f"{stem}-{n}.jpg"
    photos_dir.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(photos_dir / name, "JPEG", quality=85)
    return name


def to_dispatch(name: str, data: bytes, now: datetime, editor: str) -> tuple[str | None, str, list[tuple[str, bytes]]]:
    """(text as written when the file already has front matter, else None), markdown story text, pictures."""
    ext = Path(name).suffix.lower()
    if ext == ".docx":
        text, pics = docx_to_md(data)
        return None, text, pics
    if ext == ".pdf":
        return None, pdf_to_md(data), []
    raw = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if re.match(r"^---\n(?:[^\n]*\n)*?kind:[\s\S]*?\n---", raw):
        return raw, "", []
    if ext in (".html", ".htm") or re.match(r"^\s*<(!doctype|html)", raw, re.I):
        return None, html_to_md(raw), []
    return None, tidy(raw), []


# Desk lines (Dec 12 2026, Matthew's tablet gamer): a line of its own reading "Game: 401911051", "Kind: arena" or
# "Team: kent-state" anywhere in the story sets that field and is taken out of the text.
_DESK_LINE = re.compile(r"(?im)^[ \t*_]*(game|kind|team|filed from)[ \t]*[:=][ \t]*([^\n]+?)[ \t*_]*$\n?")


def desk_lines(body: str) -> tuple[str, dict[str, str]]:
    found: dict[str, str] = {}

    def take(m: re.Match) -> str:
        k = m.group(1).lower().replace("filed from", "kind")
        v = m.group(2).strip()
        if k == "game":
            g = re.search(r"\d{6,}", v)  # a bare id or an ESPN game link
            if not g:
                return m.group(0)
            v = g.group(0)
        found.setdefault(k, v)
        return ""
    return tidy(_DESK_LINE.sub(take, body)), found


def find_game(teams: list[str], date: str) -> tuple[str, str]:
    """(game id, home team key) for the one game on `date` (ET) or the day before that has every named team;
    ("", "") when none or several fit. Lets a headline like "UMass at Kent State" land on that game's page."""
    if not teams:
        return "", ""
    from datetime import date as _d, timedelta
    from .config import LEAGUES
    try:
        day = _d.fromisoformat(date)
    except ValueError:
        return "", ""
    days = {day, day - timedelta(days=1)}
    hits: dict[str, str] = {}
    for lg in LEAGUES.values():
        f = lg.data_dir / "schedule.json"
        if not f.exists():
            continue
        try:
            games = json.loads(f.read_text()).get("games", [])
        except ValueError:
            continue
        for g in games:
            keys = {(g.get("home") or {}).get("key"), (g.get("away") or {}).get("key")}
            if not set(teams) <= keys:
                continue
            try:
                when = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET).date()
            except (KeyError, ValueError):
                continue
            if when in days:
                hits[str(g["game_id"])] = (g.get("home") or {}).get("key") or teams[0]
    return next(iter(hits.items())) if len(hits) == 1 else ("", "")


def file_text(story: dict[str, str], date: str, photos: list[str], source: str) -> str:
    body, desk = desk_lines(story["body"])
    story = {**story, "body": body}
    lines = ["---", "kind: " + (desk.get("kind") or "computer").replace("\n", " ")]
    named = find_teams(story["title"]) or find_teams(Path(source).stem)
    game, home = desk.get("game", ""), ""
    if not game and len(named) == 2:  # "UMass at Kent State": both schools named, and they play that night
        game, home = find_game(sorted(named), date)
    team = desk.get("team") or (next(iter(named)) if len(named) == 1 else home)
    if game:
        lines.append("game: " + game)  # shows on the game page; both teams' pages pick it up from the game
    if team:
        lines.append("team: " + team)  # notes.parse files it with the team's conference
    if story["title"]:
        lines.append("title: " + story["title"].replace("\n", " "))
    if story["author"]:
        lines.append("author: " + story["author"].replace("\n", " "))
    words = len(story["body"].split())
    if words >= ARTICLE_WORDS and story["title"]:
        lines.append("format: article")
    lines += ["photo: " + p for p in photos]
    lines += ["source: " + source.replace("#", " "), "date: " + date, "---", "", story["body"].strip(), ""]
    return "\n".join(lines)


def run(inbox: Path = INBOX, notes_dir: Path = notes.NOTES_DIR, photos_dir: Path = notes.PHOTOS_DIR,
        ledger_path: Path = LEDGER, now: datetime | None = None) -> list[str]:
    """Turn every file waiting in the inbox into a dispatch. Returns the dispatch paths written."""
    now = (now or datetime.now(ET)).astimezone(ET)
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
    editor = notes.house_editor()
    done: list[str] = []
    for f in sorted(inbox.glob("*")) if inbox.exists() else []:
        if not f.is_file() or f.name.startswith((".", "~$")):
            continue
        if f.suffix.lower() not in EXTS:
            print(f"skip {f.name}: not a Word, text or Markdown file")
            f.unlink()
            continue
        try:
            as_written, text, pics = to_dispatch(f.name, f.read_bytes(), now, editor)
        except Exception as e:  # a broken file should not stop the others
            print(f"could not read {f.name}: {e}")
            f.unlink()
            continue
        key = f.name.lower()
        prev = ledger.get(key)
        stem = prev["stem"] if prev and (notes_dir / (prev["stem"] + ".md")).exists() else None
        if as_written is not None:
            out = as_written if as_written.endswith("\n") else as_written + "\n"
            date = now.date().isoformat()
        else:
            story = split_story(text, editor)
            if not story["body"] and not pics:
                print(f"skip {f.name}: empty")
                f.unlink()
                continue
            if not stem:
                stem = f"{now.date().isoformat()}-{slugify(story['title'] or Path(f.name).stem) or 'outbox'}-{now:%H%M}"
            date = stem[:10]
            # photos: keep the names a previous save used, so an update does not pile up copies
            names = [p for p in (save_photo(b, stem, i + 1, photos_dir) for i, (_, b) in enumerate(pics)) if p]
            out = file_text(story, date, names, f.name)
        if not stem:
            stem = f"{now.date().isoformat()}-{slugify(Path(f.name).stem) or 'outbox'}-{now:%H%M}"
        notes_dir.mkdir(parents=True, exist_ok=True)
        path = notes_dir / (stem + ".md")
        if path.exists():  # an update that moves the story to another conference leaves a forwarding page behind
            old_meta, _ = notes.parse(path.read_text())
            new_meta, _ = notes.parse(out)
            old_lg, new_lg = (old_meta.get("league") or "mac").lower(), (new_meta.get("league") or "mac").lower()
            moved = notes._list(old_meta.get("moved_from"))
            if old_lg != new_lg and old_lg not in moved:
                moved.append(old_lg)
            moved = [k for k in moved if k != new_lg]
            if moved and "\nmoved_from:" not in out and "\ndate: " in out:
                out = out.replace("\ndate: ", "\nmoved_from: " + ", ".join(moved) + "\ndate: ", 1)
        path.write_text(out)
        ledger[key] = {"stem": stem, "updated": now.isoformat(timespec="seconds")}
        f.unlink()
        done.append(str(path))
        print(("updated " if prev and prev.get("stem") == stem else "filed ") + f"{f.name} -> {path.name}")
    if done:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps(ledger, indent=1, sort_keys=True) + "\n")
    return done


if __name__ == "__main__":
    written = run()
    gh_out = __import__("os").environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as fh:
            fh.write(f"filed={len(written)}\n")
    sys.exit(0)
