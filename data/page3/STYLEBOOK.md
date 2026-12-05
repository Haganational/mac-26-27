# Page 3 style book (night desk, Dec 5 2026)

Matthew's order: "a quality page 3 listing for every school every town... Harper's Index number-quick quip
style or something else quirky... think Newsweek or Esquire 1990s or New Yorker Talk of the Town or cartoon."
"Have variation. I don't want 286 copycats." "286 living yearbooks." Page 3 sits on each school's landing
page (templates/_page3.html, mac/page3.py) and is kept, in fiction, by that school's AI anchor at the
hometown paper.

## What you file
One file per school: data/page3/<team key>.json. Gold samples to study first: ohio.json (index + talk +
cartoon, with a film link), toledo.json (conventional wisdom + route map + timeline + want ads), ball-state.json
(yearbook superlatives + ledger + cartoon). Match their quality, never their shape or jokes.

    {"key": "<team key>", "stringer": "<your desk name>", "filed": "2026-12-05",
     "title": "...", "dek": "one italic line",
     "style": {"frame": ..., "ornament": ..., "stamp": "34 characters at most", "cols": 1 or 2, "accent": "#rrggbb"},
     "blocks": [2 to 4 blocks],
     "design_ideas": [2 to 4 ideas for THIS town's page],
     "pitches": [1 to 3 story ideas beyond the page]}

### Forms (each block picks one)
- index: Harper's Index. items [{label, value, src}]. The label sets it up, the value lands it. 6 to 9 items.
- talk: Talk of the Town. paras [1 to 3 short paragraphs, 60 to 140 words in all], sources [urls]. Dry, exact, amused.
- cartoon: scene (what the drawing shows, 1 to 2 sentences) + caption (one line, in quotes). No src needed.
- cw: 1990s Newsweek Conventional Wisdom. items [{who, arrow: up|down|flat, line, src?}]. 4 to 6 items.
- list: an Esquire-style numbered list (rules, dubious achievements, things a town knows). items [{text, src?}].
- superlatives: yearbook honors. items [{award, who, line, src?}]. 4 to 6.
- ledger: two columns set against each other. heads [left, right], items [{left, right, src}].
- classifieds: mock want ads from the hometown paper. items [{head, text}]. Jokes only, 3 to 5.
- quote: one real, sourced pull quote. text, by, src.
- timeline: items [{year, text, src}]. 4 to 6.
- map: a traced route (see above). stops, route, miles, minutes, src come from the tool.
- bars: a small bar chart. items [{label, value (a number), src, show?}]. `show` is the printed figure ("$97,200").
A block may carry a `title` and a one-line italic `note`.
Style: frame is one of rule, box, double, ticket, scallop, tape, ledgerline, postcard. Ornament is one of
❦ ✶ ◆ ☞ § ✠ ❧ ✦ ⁂ ♦ ☙ ✽ ▲ ● or "". The accent may be a school color if it reads on light paper.
The sheet already wears your conference's BricksIt paper stock and nameplate face.

## Variety rules (the whole point)
- No two pages in your league share the same set of forms in the same order.
- No lead form opens more than three pages in your league. Use at least seven of the eleven forms across the league.
- Titles: no formula. At most two "The <Town> Index" titles per league. A title should only fit this town.
- Spread the frames and ornaments around. Never reuse a joke, a caption or a want ad across schools.
- Write the page in the anchor's voice and lean (the brief gives it). The anchor is the page's keeper.
- Build each page around what is singular about the place: the arena, a building, an upset, a strange vote,
  a famous graduate, the weather, the river, the factory.

## Matthew's notes on the first samples (Dec 5, 1:40 AM): read twice
- "Six freaking Wikipedia citations... COME ON." Later (Dec 5, 7:58 AM): "you can use wikipedia just
  not exclusively." Wikipedia may be a source, never the main one: `python -m mac.page3` fails a page where more
  than a quarter of its sources are Wikipedia. Follow the article's own footnote to the primary source and open that, or go
  straight to primary: the school's athletics site and media guide or record book, the university's own news and
  archives, the student paper, the local paper, NCAA records, Census (censusreporter.org is fine), NCES, city and
  county records, court and state documents. Fewer facts from real sources beat many from the encyclopedia.
  If a fact has no primary source you could open, cut it. If a site blocks the fetcher, a search result that
  quotes the exact fact from that page may stand, with that page's URL as `src` and `"via": "search"` on the item.
- "This is getting too sing-songy... let's not let them devolve to slop cliche tropes." The anchor's lean is a
  point of view, not a running gag. No jokes about the anchor's tics (caps lock, binders, bees, catchphrases,
  "back in '85"). The anchor may appear once, lightly, or not at all. The town is the star.
- He wants tie-ins to our own work. Link our films with a block `link` {text, url} where they fit
  (data/films.json lists them by school, YouTube ids: https://youtu.be/<id>), and our own pages.
- Route maps are wanted. The `map` form draws a traced driving route: run
  `python tools/page3_route.py "Label=?Place name, Town" "Label=?Place name, Town"` and paste the block it
  prints, then add a `title` and an optional `caption`. Use it for a rivalry drive, a road-trip leg, the walk
  from the old gym to the new one. No more than one map per league in three; make it earn its space.
- Our editor, Matthew Hagan, gets a credit line on every page automatically. Do not write it in.

## Facts
- Run `python tools/page3_brief.py <league key>` for leads: checked town and campus facts, the research desk's
  notes, the paper, the anchor. Census, NCES and school-site URLs there are usable as is. Anything there that
  cites Wikipedia should be traced to a primary source where you can; Wikipedia may stay for the odd fact.
- Every number, date, score, name-and-deed and record on the page must trace to a `src` (or to a talk block's
  `sources`). If you do sums (a share, a gap in years), keep them simple and correct, and cite the inputs' source.
- No superlatives ("first", "only", "largest") unless the source says so in those words.
- "desk notes (not for print)" are not for print. Notes marked [current] may be stale: use only what the note states.
- Fresh research: you may open the web, sparingly (your brief gives the cap). A fact from the web needs the URL
  of a page you opened and read in this task. If you could not open it, do not print it.
- Jokes need no source, but a joke must not smuggle in a fact.

## Who is fair game
- Towns, teams, mascots, weather, rivals, institutions, coaches' public records, our own anchors.
- The president, the administration and fascist organizations are fair game when a sourced fact supports the line.
  No hedging that protects the powerful. No "in fairness".
- Private people never. No students, no staff by name unless they are public figures in a public role.
  Nothing about crime victims. Punch up or sideways.

## Copy desk (Matthew's voice: thorough, classy, saucy; elegant, not gaudy)
- Banned: em dashes, "here's the thing", "here's the rub", "from X to Y" constructions, "not just X but Y",
  "it's not X, it's Y", testament, tapestry, nestled, boasts, vibrant, "rich history", "let that sink in".
- No clipped three-beat rhythm tricks. Full sentences. Dry beats loud. One exclamation point per league, if that.
- AP-ish style: Dec. 5; 7,300; percent spelled out in prose.

## Design ideas and pitches (creative license, encouraged)
- design_ideas: 2 to 4 per school, specific to that town page (a motif, a texture, an illustration, a color
  trick, a recurring gag), with a nod to your conference paper's look. These go to Matthew, not on the site.
- pitches: 1 to 3 per school of copy beyond this assignment. Matthew's priority beats: arena stories, local
  sports stories, the team in the community (good or bad), social justice stories, anti-corruption stories,
  local architecture stories. Each: {"beat": arena|local-sports|community|social-justice|anti-corruption|
  architecture|other, "headline", "pitch" (2 to 3 sentences: the story and why it is ours), "sources": [urls
  you have], "still_to_check": "what a reporter must confirm"}. Leads only; do not assert unchecked claims as fact.

## Before you hand in
`python -m mac.page3 <key> <key> ...` must say every page can print. Then re-read each page once as the copy
desk. Do not touch git, templates or any file outside data/page3/.
