"""python tools/page3_brief.py <league key> [team key ...]: the sourced material a Page 3 stringer writes from.
Prints, per school: the checked facts (data/school_facts.json), the research desk's notes (flavor.json),
the hometown paper, the anchor and their lean, the coach and the arena."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mac import leagues, weekly  # noqa: E402

lg = leagues.ALL[sys.argv[1]]
want = set(sys.argv[2:])
D = ROOT / "data"
facts = json.loads((D / "school_facts.json").read_text())["schools"]
fl_path = D / ("flavor.json" if lg.key == "mac" else f"leagues/{lg.key}/flavor.json")
flavor = json.loads(fl_path.read_text()) if fl_path.exists() else {"teams": {}, "rivalries": {}}
papers = json.loads((D / "papers.json").read_text())["papers"]
leans = json.loads((D / "anchor_leans.json").read_text())["leans"]
_a = json.loads((D / "anchors.json").read_text())["anchors"]
anchors = _a if isinstance(_a, dict) and "ohio" in _a else {a["school"]: a for a in (_a.values() if isinstance(_a, dict) else _a)}
p = weekly.PAPERS.get(lg.key, {})
print(f"# {lg.name} ({lg.key}) · BricksIt paper: {p.get('name','').replace('*','')} · capital {p.get('capital')} · motto: {p.get('motto')} · look: {p.get('style')}, {p.get('tone')} stock, accent {p.get('accent')}\n")
for t in lg.teams:
    if want and t.key not in want:
        continue
    f = facts.get(t.key, {})
    print(f"\n## {t.key} · {t.name} · {f.get('town')}, {f.get('state')}")
    pp = papers.get(t.key, {})
    print(f"paper: {pp.get('title')} | arena: {getattr(t, 'arena', '')} | colors/meta: {getattr(t, 'color', '')}")
    ln = leans.get(t.key, {})
    a = anchors.get(t.key) or next((v for k, v in anchors.items() if k.lower() in (t.short.lower(), t.name.lower())), None)
    print(f"anchor: {(a or {}).get('name')} ({(a or {}).get('age')}) | lean: {ln.get('lean')} | pet: {ln.get('pet')} | rival: {ln.get('rival')}")
    print("FACTS (value · year · source):")
    for k, v in f.items():
        if isinstance(v, dict) and v.get("value") not in (None, ""):
            extra = " · ".join(str(v[x]) for x in ("year", "note", "who", "money_from", "what") if v.get(x))
            print(f"  {k}: {v['value']}{' · ' + extra if extra else ''} · {v.get('source','')}")
    if f.get("notes"):
        print(f"  desk notes (not for print): {f['notes'][:500]}")
    ft = flavor["teams"].get(t.key, {})
    if ft:
        print(f"RESEARCH DESK NOTES (home floor: {ft.get('home_floor')}):")
        for n in ft.get("home_lines", []) + ft.get("lines", []):
            if isinstance(n, dict):
                print(f"  [{n.get('kind')}] {n['text']} · {n['source']}")
            else:
                print(f"  [house] {n}")
for pair, r in flavor.get("rivalries", {}).items():
    if not want or want & set(pair.split("|")):
        for n in r.get("lines", []):
            if isinstance(n, dict):
                print(f"\nRIVALRY {pair}: {n['text']} · {n['source']}")
