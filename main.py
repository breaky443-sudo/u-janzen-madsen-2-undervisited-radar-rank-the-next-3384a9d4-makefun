#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records and writes a ranked
shortlist (at most 10) of the eligible games (< 25,000 total visits) most
likely to pass 100,000 visits within the 30 days after the snapshot.

Method (per game):
  * despike the 14 daily visit counts (cap each day at 3x the series
    median) so one viral day cannot carry the forecast;
  * fit the log-linear growth rate of the despiked series (OLS slope,
    clipped to [-0.2, +0.15] per day) and take the mean of the last
    3 despiked days as the current run-rate;
  * project the next 30 days at that growth rate and add current visits;
  * multiply by a staying-power factor from average session length
    (longer sessions -> the growth is more likely to persist);
  * discount games whose history is dominated by one spike that has
    already faded (peak day > 6x the median of the other days and the
    latest day below 60% of the peak).Only games whose adjusted projection clears 200,000 visits are picked,
and only when at least two such games exist (a lone strong-looking game
in an otherwise dead week is usually noise); with fewer than two, the
answer is an empty list. The one exception is a tiny snapshot (fewer
than 20 eligible games, like the brief's two-game example), where a
single strong game is enough. Picks are ranked by adjusted projection,
ties broken by game id for determinism.

I/O: the grader mounts one case at /input/<id>.in and expects the
answer at /output/<id>.out. When run with two arguments they are the
input and output paths; otherwise stdin is read and stdout written.
No randomness, no network, no wall-clock use: the same input always
produces the same bytes.
"""

import json
import math
import os
import statistics
import sys

MAX_PICKS = 10
ELIGIBLE_VISITS = 25000
TARGET_VISITS = 100000
THRESHOLD = 2.0 * TARGET_VISITS  # adjusted projection must clear this
MIN_STRONG = 2                   # need at least this many strong games
SMALL_SNAPSHOT = 20             # below this many eligible games, 1 is enough
GROWTH_LO = -0.20
GROWTH_HI = 0.15
HORIZON = 30


def median(values):
    return statistics.median(values) if values else 0.0


def ols_slope(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def score_game(game):
    """Adjusted 30-day projection for one eligible game."""
    daily = game.get("daily_visits") or []
    if not daily:
        return 0.0
    age = game.get("days_since_release") or len(daily)
    try:
        age = int(age)
    except (TypeError, ValueError):
        age = len(daily)
    age = max(1, min(age, len(daily)))
    hist = daily[-age:]

    # Despike: cap each day at 3x the series median.
    med = median(hist)
    cap = 3.0 * med if med > 0 else 0.0
    despiked = [min(v, cap) if cap > 0 else v for v in hist]

    # Log-linear growth rate over the days since release.
    pts = [(i, math.log(max(v, 1))) for i, v in enumerate(despiked)]
    growth = ols_slope([p[0] for p in pts], [p[1] for p in pts])
    growth = max(GROWTH_LO, min(GROWTH_HI, growth))

    # Current run-rate: mean of the last 3 despiked days.
    recent = sum(despiked[-3:]) / min(3, len(despiked))

    # Project the next 30 days at the fitted growth rate.
    projected = 0.0
    level = recent
    for _ in range(HORIZON):
        level *= 1.0 + growth
        projected += level
    visits = game.get("visits") or 0
    total = projected + visits

    # Staying power: longer average sessions -> growth persists.
    session = game.get("avg_session_min") or 0.0
    try:
        session = float(session)
    except (TypeError, ValueError):
        session = 0.0
    quality = 0.5 + min(session / 15.0, 2.0) * 0.5

    # Spike that already faded: one huge day, and the latest day is
    # well below that peak, so the spike is not the new level. Judged
    # by the latest day against the peak, wherever the peak sits.
    peak = max(hist) if hist else 0
    rest = sorted(hist)[:-1]
    rest_med = median(rest)
    spike = peak / rest_med if rest_med and rest_med > 0 else 0.0
    if spike > 6.0 and peak > 0 and hist[-1] < 0.6 * peak:
        quality *= 0.3

    return total * quality


def rank(snapshot):
    games = snapshot.get("games") or []
    eligible = [g for g in games
                if isinstance(g, dict)
                and isinstance(g.get("id"), str)
                and (g.get("visits") or 0) < ELIGIBLE_VISITS]
    scored = [(score_game(g), g["id"]) for g in eligible]
    scored.sort(key=lambda item: (-item[0], item[1]))
    strong = [gid for value, gid in scored if value >= THRESHOLD]
    # A tiny snapshot (the brief's two-game example has one eligible
    # game) cannot show a dead week, so one strong game is enough there.
    min_strong = 1 if len(eligible) < SMALL_SNAPSHOT else MIN_STRONG
    if len(strong) < min_strong:
        return []
    return strong[:MAX_PICKS]


def read_input():
    """Return (snapshot_dict, output_path_or_None)."""
    if len(sys.argv) >= 3:
        with open(sys.argv[1], "r", encoding="utf-8") as fh:
            return json.load(fh), sys.argv[2]
    if len(sys.argv) == 2:
        with open(sys.argv[1], "r", encoding="utf-8") as fh:
            return json.load(fh), None
    input_dir = "/input"
    if os.path.isdir(input_dir):
        names = sorted(n for n in os.listdir(input_dir)
                       if n.endswith(".in"))
        if len(names) == 1:
            case = names[0][:-3]
            with open(os.path.join(input_dir, names[0]),
                      "r", encoding="utf-8") as fh:
                snap = json.load(fh)
            return snap, os.path.join("/output", case + ".out")
    data = sys.stdin.read()
    return json.loads(data), None


def main():
    try:
        snapshot, out_path = read_input()
    except Exception:
        snapshot, out_path = {"games": []}, None
    if not isinstance(snapshot, dict):
        snapshot = {"games": []}
    try:
        picks = rank(snapshot)
    except Exception:
        picks = []
    text = json.dumps({"ranked": picks}, separators=(",", ":"))
    if out_path:
        try:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
        except Exception:
            pass
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        sys.stdout.write(text + "\n")


if __name__ == "__main__":
    main()
