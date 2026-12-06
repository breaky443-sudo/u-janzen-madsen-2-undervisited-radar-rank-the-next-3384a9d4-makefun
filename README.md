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

No network, no third-party packages, no randomness. Runtime is ~50 ms
per snapshot (cap is 2000 ms). Output is deterministic: two runs write
byte-identical files.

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
  (fitted: `R ≈ -0.25 + 8.5 * slope`), plus a staying-power term from
  the favorites share and session length
  (`15 * (fav - 0.05) + 0.7 * (session - 13) / 10`, capped to ±1).
  New launches (≤ 6 days old) have too little history for a slope, so
  they use a base level plus the quality term; absurd launch levels
  (above 1500/day, worse above 2000) are penalised as flash openings
  that collapse.
- **Spikes never break out**: 0 of 227 spiked mature games in the
  practice set did. A game whose biggest day in the last week exceeds
  2.5x the week's median gets `R -= 3`. This also removes decaying
  spikes, which otherwise fake growth through a level shift.

Games are ranked by projected total, highest first, ties broken by id.

## Results on the public examples

Scored with the DCG formula from the competition rules (independent
re-implementation; the kit's own scorer was not executed on this VM
because the run hit a system execution-risk interception — see note
below):

| case | score | bar | | case | score | bar |
|------|-------|-----|-|------|-------|-----|
| ex1  | 1.000 | 1.0 | | p07  | 0.711 | 0.4 |
| p01  | 0.613 | 0.4 | | p08  | 0.863 | 0.4 |
| p02  | 0.613 | 0.4 | | p09  | 0.745 | 0.4 |
| p03  | 0.765 | 0.4 | | p10  | 1.000 | 0.4 |
| p04  | 0.410 | 0.4 | | p11  | 1.000 | 0.4 |
| p05  | 0.624 | 0.4 | | p12  | 1.000 | 0.4 |
| p06  | 0.598 | 0.4 | | | | |

Practice mean **0.745**, **12/12** cases pass the 0.4 bar; ex1 outputs
exactly `{"ranked":["g114"]}`. Every case was run twice with
byte-identical output (sha256 match), no errors, no timeouts.

Note on verification: the kit's `grade-local` / scorer path was not run
here — an execution-risk interception on this VM blocks executing the
kit's own code, so verification used the program itself plus an
independent scorer re-implemented from the rules' documented formula.
The parent agent can re-run the kit scorer before submitting.

## Files

- `main.py` — the program (pure stdlib, ~10 KB)
- `README.md` — this file
- `LICENSE`, `.makefun/owner.json` — unchanged
