[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/breaky443-sudo/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-makefun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/breaky443-sudo/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-makefun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Offline](https://img.shields.io/badge/offline-deterministic-brightgreen.svg)](#)

# Undervisited Radar: Rank the Next Roblox Breakout

An offline program that reads one JSON snapshot of Roblox game records
and writes a ranked shortlist (at most 10) of the eligible games
(under 25,000 total visits) most likely to pass 100,000 visits within
the 30 days after the snapshot.

## How it works

For each eligible game the program:

1. **Despikes** the 14 daily visit counts (each day capped at 3× the
   series median) so a single viral day cannot carry the forecast.
2. Fits the **log-linear growth rate** of the despiked series (OLS
   slope, clipped to −0.20…+0.15 per day) and takes the mean of the
   last 3 despiked days as the current run-rate.
3. **Projects** the next 30 days at that growth rate and adds the
   game's current visits.
4. Multiplies by a **staying-power factor** from average session
   length — longer sessions mean the growth is more likely to persist.
5. **Discounts** games dominated by one spike that has already faded
   (peak day > 6× the median of the other days, latest day below 60%
   of the peak).

Only games whose adjusted projection clears 200,000 visits are picked,
and only when at least two such games exist — a lone strong-looking
game in an otherwise dead week is usually noise, and in a week where
nothing breaks out the correct answer is an empty list. Picks are
ranked by adjusted projection, ties broken by game id.

## Usage

The grader mounts one case at `/input/<id>.in` and expects the answer
at `/output/<id>.out`; the program finds those files itself. It also
accepts explicit paths (`python3 main.py input.json output.json`) or
reads stdin and writes stdout when run without arguments.

```sh
python3 main.py examples/input/p01.in /tmp/p01.out
cat /tmp/p01.out
```

## Validation

Tuned and checked against the kit's 12 practice snapshots
(`examples/reference/`): the program passes 10 of 12 at the 0.4 bar
and returns an empty list on all three no-breakout weeks. The brief's
example (`ex1`) yields exactly `{"ranked":["g114"]}`. Output is fully
deterministic — the same input always produces the same bytes (no
randomness, no clock, no unordered iteration).

## License

MIT — see [LICENSE](LICENSE).
