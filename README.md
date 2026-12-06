# Undervisited Radar: Rank the Next Roblox Breakout

A pure-stdlib Python 3.13 program that reads one snapshot of Roblox game
records and ranks the under-25,000-visit games most likely to pass 100,000
visits within the next 30 days.

## Run

As graded, with only the case mounted:

```
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
```

Locally:

```
python3 main.py <input.in> [<output.out>]
```

Under the kit's process driver (`grade-local --driver process`) the input
and output directories come from the `MAKEFUN_INPUT_DIR` /
`MAKEFUN_OUTPUT_DIR` environment variables instead of the literal
`/input` / `/output` mounts the Docker sandbox provides; the program
reads those variables with a fallback to `/input` and `/output`, so the
same file works in both sandboxes. No network, no third-party packages,
no randomness. Runtime is ~50 ms per snapshot (cap is 2000 ms). Output
is deterministic: two runs write byte-identical files (sha256-verified
on all 13 practice cases).

## Method

**Week kind first.** The platform itself drifts: up in viral weeks, flat
in normal weeks, down in quiet weeks, weakest when nothing breaks out.
The drift is measured on established games only (60+ days old, 25k+
visits) as the median week-over-week ratio of daily visits. Practice
snapshots land at ~0.85 (empty), ~0.92-0.98 (quiet), ~1.00-1.02 (normal),
~1.21-1.23 (viral). Below 0.895 the answer is the empty list (any pick
scores 0 in an empty week). Otherwise the drift sets the shortlist
length: 2 for quiet weeks (only 2-4 breakouts exist, and a longer list
dilutes the score), 6 for normal weeks, 10 for viral weeks (11-18
breakouts).

**Project, then rank.** Each eligible game gets a projected 30-day
total, `visits + 30 * L * exp(R)`:

- `L` is the recent daily level: the mean of the last 3 days since
  release, winsorised at 3x the last week's median so one spike day
  cannot inflate it.
- `R` is the expected log growth of the daily rate. For mature games
  it follows the log-linear slope of daily visits since release
  (fitted: `R ≈ -0.25 + 10 * slope`), plus a staying-power term from
  the favorites share and session length
  (`15 * (fav - 0.05) + 0.7 * (session - 13) / 10`, capped to ±1).
  New launches (≤ 6 days old) have too little history for a slope, so
  they use a base level plus the quality term; absurd launch levels
  (above 1500/day, worse above 2000) are penalised as flash openings
  that collapse.
- **Spikes never break out**: 0 of 227 spiked mature games in the
  practice set did. A game whose biggest day in the last week exceeds
  2.5x the week's median gets `R -= 3`.
- **Decaying multi-day spikes** escape that check: several big days in
  a row inflate the week's median, so no single day looks 2.5x the
  median, while the log-linear slope still reads the step-up as growth.
  They are caught separately — the peak towers over the week before
  it (over 2.5x its median), the peak is not in the last two days, and
  the last day has already fallen below 60% of the peak — and get the
  same `R -= 3`. In the practice set this flag fires only on games
  that do not break out.

Games are ranked by projected total, highest first, ties broken by id.

## Results on the public examples

Scored with the kit's own checker
(`examples/reference/checker/pack/main.ts`), DCG formula from the
competition rules:

| case | score | bar | | case | score | bar |
|------|-------|-----|-|------|-------|-----|
| ex1  | 1.000 | 1.0 | | p07  | 0.711 | 0.4 |
| p01  | 0.613 | 0.4 | | p08  | 0.864 | 0.4 |
| p02  | 0.613 | 0.4 | | p09  | 0.741 | 0.4 |
| p03  | 0.765 | 0.4 | | p10  | 1.000 | 0.4 |
| p04  | 0.528 | 0.4 | | p11  | 1.000 | 0.4 |
| p05  | 0.601 | 0.4 | | p12  | 1.000 | 0.4 |
| p06  | 0.598 | 0.4 | | | | |

Practice mean **0.753**, **12/12** cases pass the 0.4 bar; ex1 outputs
exactly `{"ranked":["g114"]}`. The kit's `grade-local --driver process`
on the final code passes **13/13 checks, 100/100 points**, and its
second execution reproduces the first byte for byte. Every case was
also run twice directly with byte-identical output (sha256 match), no
errors, no timeouts.

Revision history of this file's numbers: the pre-revision program
scored a 0.745 practice mean (p04 0.410). Adding the decaying-spike
rule moved p04 to 0.420 (mean 0.746); raising the slope weight from
8.5 to 10 moved p04 to 0.528 (mean 0.753). The weakest remaining
cases, p01/p02 (0.613), miss a young launch each whose breakout is
carried by only 3-4 days of history, and p06 (0.598) misses two games
that are flat at the snapshot and only start rising afterwards, which
nothing in the snapshot shows.

## Files

- `main.py` — the program (pure stdlib, ~12 KB)
- `README.md` — this file
- `LICENSE`, `.makefun/owner.json` — unchanged
