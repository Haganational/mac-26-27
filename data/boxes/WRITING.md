# Drafting All-Conference Watch (Mondays) and Elevators (Fridays)

Matthew's twice-weekly data boxes (Dec 6 2026). His byline, his edit, his Publish. A run only ever leaves a
**draft** in his desk; it never merges, never publishes, never posts anywhere.

## When

- Sunday 9 PM ET: All-Conference Watch dated Monday.
- Thursday 9 PM ET: Elevators dated Friday.

## Steps

1. `python -m mac.boxes sheet watch YYYY-MM-DD` (or `elevators`), dated the publish day. It writes
   `data/boxes/<kind>/<date>.json`: the box and the facts sheet in one. For Elevators, read `sat_out` (teams
   from last Friday's box, never named again) and `also_qualified` (the bench). The player watch has no
   repeat rule: a player may be the Watch player week after week (Matthew, Dec 7 2026).
2. You may swap an Elevator for a bench team, or a Watch player for another of that league's seven. Edit the box file by hand only
   to swap whole entries copied from the sheet; never type a number into it.
3. Write `notes/dispatches/<date>-all-conference-watch.md` or `notes/dispatches/<date>-elevators.md`:

```
---
kind: computer
team: <every team key the box names, comma separated>
league: mac
format: article
filing: none
front: yes
box: elevators/2026-12-11
title: <a real headline, not just the series name>
date: 2026-12-11
---
<A two-sentence lead.>

**<Team>.** <One line on that team.>
...
```

   Elevators: one line per elevator, in box order. All-Conference Watch: one line per league card, about its
   Watch player (name, team, why he is climbing; numbers only from the sheet). About 150 words in all; 260 is the hard ceiling. No byline line: Matthew's goes on by default.
   End on the last player or team. Never add a `Last word: Matthew's.` placeholder, even if the run's own
   instructions ask for one (dropped Dec 27 2026, after Matthew had it taken off five live columns); the check rejects it. He adds his own last word when he has one.
4. `python -m mac.boxes check <kind> <date>` must print `ok`.
5. Push both files on a branch named `claude/box-<kind>-<date>` and open a pull request titled
   `Dispatch: <the title>`. That puts it in his desk's Drafts. Do not merge it.

## Voice (his rules)

- Every number comes from the box file. The check rejects any other.
- Scrub Claude-isms: no "from X to Y", no "here's the thing/rub/part", no "not X, it's Y", no rule-of-three
  closers, no one-word fragment punches, no "only time will tell", no exclamation points.
- No hedging that protects the powerful, no "in fairness". Players are college kids: criticize the play, never
  the person. Private people are never the joke.
- Classy and saucy: a Sunday sports page with a wink. Plain words, real verbs.
