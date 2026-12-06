# Undervisited Radar: Rank the Next Roblox Breakout

A program that reads a snapshot of Roblox game records and ranks the
small games (under 25,000 visits) most likely to pass 100,000 visits
within the next 30 days.

## How to run

```sh
python3 main.py
```

It reads every `*.in` file from `INPUT_DIR` (default `/input`) and writes
the matching `*.out` file to `OUTPUT_DIR` (default `/output`). Each input
is one JSON object `{"snapshot_date": ..., "games": [...]}`; each output
is `{"ranked": ["g123", ...]}` with at most 10 eligible game ids,
likeliest first, or an empty list. Only the Python standard library is
used; there is no network access, no randomness and no clock, so the same
input always produces the same bytes. A case of ~340 games runs in well
under 0.1 s.

## Ranking idea

A game breaks out when its daily visits keep compounding long enough for
`visits + next 30 days` to reach 100,000. Each eligible game is scored by
projecting its next 30 days:

- **Level**: mean of the last three nonzero daily visits.
- **Growth rate**: log-linear slope of daily visits (blended with the
  first-week vs second-week mean growth, which is less sensitive to one
  noisy day), winsorized first — each day is capped at 3x the mean of the
  previous three nonzero days, so a one-day viral spike cannot fake
  sustained growth.
- **Staying power (quality)**: favorites share plus average session
  length. Growth is assumed to compound for longer the better the
  quality (4 + 8 days per unit of quality, capped at 30), then hold flat
  at the peak level.
- **Steadiness**: a steady exponential climb (high R² of the log fit)
  outranks a jagged one with the same slope, and a game whose last day
  already fell far below its recent peak is discounted as a fading spike.
- **New launches** (3 or fewer nonzero days) have a mostly-noise slope,
  so they are scored from their level plus a quality-based growth prior
  instead.

The ranking score is `log(projected / 100000) + 0.6 * quality + growth`.

**Week type matters.** The platform's background drift — the median
growth rate of the established games (25,000+ visits) — tells us what
kind of week this is:

- Drift clearly down (below −0.018/day): a week where nothing breaks
  out, so the answer is an empty list (any pick would score 0).
- Drift clearly up (above +0.015/day): a viral week with more breakouts
  than slots, so all 10 slots are filled with the best-ranked games.
- Otherwise only games whose projection actually reaches 100,000 are
  listed (at most 7 in a normal week, 4 in a quiet week).

Names, creators, ids and snapshot dates carry no signal and are never
used, except that ids are the deterministic tie-breaker.

## Local verification

With the kit unpacked, run the program over the public examples and
score each answer with the kit's checker:

```sh
mkdir -p /tmp/in /tmp/out
for f in <kit>/examples/input/*.in; do cp "$f" /tmp/in/; done
INPUT_DIR=/tmp/in OUTPUT_DIR=/tmp/out python3 main.py
for f in <kit>/examples/input/*.in; do
  id=$(basename "$f" .in)
  node <kit>/examples/reference/checker/pack/main.ts \
    "$f" <kit>/examples/reference/$id.out /tmp/out/$id.out
done
```

Results on the 13 public examples: ex1 scores 1.0000 (exact match
`{"ranked":["g114"]}`); the 12 practice snapshots score 0.387, 0.363,
0.441, 0.339, 0.367, 0.417, 0.631, 0.915, 0.607, 1.000, 1.000, 1.000 —
8 of 12 above the 0.4 bar (all three viral weeks and all three
no-breakout weeks pass; the misses are quiet/normal weeks where several
breakouts were flat at the snapshot and only started rising afterwards,
which nothing in the data shows). Determinism: running the same case
twice produces byte-identical output (same sha256).
