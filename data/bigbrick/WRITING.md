# Writing an issue of The Big Brick

The Big Brick is the national weekly on the front-page newsstand: one magazine across all 27
conferences. A new issue comes out every Monday morning (Eastern) and covers the Sunday to
Saturday week that just ended. The standings page (For the Record) and nothing else updates
daily on its own.

## Steps

1. `python -m mac.bigbrick due` prints the issue number, the file to write, today's date and
   the week. If `written` is true, stop: this week's issue already exists.
2. `python -m mac.bigbrick brief > /tmp/bb-brief.json` builds the facts sheet for that week:
   every upset ranked by how far our ratings had the winner losing (`upset_by`), every
   comeback from the play-by-play (deficit, score then, the winner's lowest win chance), and
   the top 30 of our 286 with their week's results.
3. Game detail comes from `data/reports/<game_id>.json` (the written game report) and the box
   score at `data/leagues/*/boxscores/<game_id>.json`. Check every number you use against the
   box score. The reports are machine-written: do not trust a run, a "for good" or a "straight
   points" claim from a report without doing the arithmetic yourself.
4. Write `data/bigbrick/NNN.json`. Copy the shape of the previous issue. Date it today, set
   `week` to the brief's week, `byline` "Hardwood Bricks staff".
5. Validate: `python -c "import json; json.load(open('data/bigbrick/NNN.json'))"`, then build the
   hub (see the big-brick notes) or at least `python -m pytest -q tests/test_bigbrick.py`.

## What goes in it

- **cover**: the week's biggest upset or best story. `kicker`, `headline`, `deck`, `game_id`,
  `body` of 3 or 4 paragraphs, `sources` (a list, not shown, for the editor).
  - **The long lens (house rule, Matthew, Dec 15 2026):** tie the game to its place. A
    historian's long view and a social-justice advocate's eye: who built the town, who paid
    for it, who was shut out. Name who paid; never glaze capital, boosters or founders.
  - **The picture:** `cover.image` = `{"file", "caption", "credit"}`, file saved in
    `templates/static/bigbrick/`. Public-domain black-and-white of generations ago only:
    Library of Congress items marked "No known restrictions on publication", or Wikimedia
    Commons public domain. Never Getty, never a wire photo, never a game photo. The caption
    tells the place's story in a sentence or three.
  - Source every historical fact: archives, the school's own records, local press, court
    records, the National Park Service, the Smithsonian. Wikipedia is fine to start from but
    never the only source.
- **upsets**: 5 items, ranked, winners from our 286 only (skip a power-conference team beating
  one of ours). `headline` "Winner over Loser", `score`, `where` (city, AP state style),
  `expected` ("Team by N", from `upset_by`), `body` one or two sentences with something from
  the box score. If the cover is an upset, it is No. 1 and its body points to the cover.
- **also**: one paragraph of the next few upsets and anything odd.
- **comebacks**: 4 items, biggest deficit first. `deficit`, `headline` "Winner N, Loser N",
  `where`, `when` (weekday), `body` with the score at the low point, the time, and the win
  chance when the brief has a believable one (skip any above 50 percent: that's bad data).
- **stories**: 4 or 5, `{"lean": "local" | "at-large", "kicker", "headline", "body": [...]}`.
  At-large: the top of our 286 and the bubble. Local: towns, buildings, crowds, coaches.
  Lean on the brief's contenders list.
- The **Mid-Nationals** box fills itself from `data/awards/<date>.json`; don't write it.

## Never

- Never write, edit or move anything in `data/bigbrick/feature/`. That is Matthew's lead
  feature slot, in his words, under his byline.
- Never put Matthew's name on anything you write.
- No "from this to that", no clipped rhythm tricks, no "here's the thing". Plain declarative
  sentences, numbers doing the work. Private people never appear; coaches, players, officials
  and institutions are fair game.
- No X/Twitter links.
