#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot per .in file from INPUT_DIR (default /input) and writes
{"ranked": [...]} to the matching .out file in OUTPUT_DIR (default /output).

Idea, in one paragraph: a game breaks out when its daily visits keep
compounding long enough for visits + the next 30 days to reach 100,000.
So each eligible game (visits < 25,000) is scored by projecting its next
30 days from its recent daily level and its log-linear growth rate, with
the growth assumed to last longer the better its staying power (favorites
share and session length). Single-day spikes are winsorized against the
local level so a one-day viral spike cannot fake sustained growth; a game
whose last day already fell far below its recent peak is discounted as a
fading spike, and a steady exponential climb (high R^2 of the log fit)
outranks a jagged one with the same slope. New launches with only a few
days of history are scored from their level plus a quality-based growth
prior instead of a noisy two-point slope.
The whole platform's drift (median growth of the established games) tells
us what kind of week this is: in a dead week (platform drifting clearly
down) we output an empty list, in a viral week we fill all 10 slots, and
otherwise we only list games whose projection actually reaches 100,000.

Only the standard library is used. No randomness, no network, no clock:
the same input always produces the same bytes.
"""

import json
import math
import os
import sys

INPUT_DIR = os.environ.get("INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/output")

# Tuned on the 12 public practice snapshots (see README.md).
DEAD_PLAT = -0.018    # platform slope below this -> a week where nothing breaks out
VIRAL_PLAT = 0.015    # platform slope above this -> a viral week
QUIET_PLAT = -0.005   # platform slope above this -> normal week, else quiet week
GROW_DAYS_BASE = 4.0  # growth lasts at least this many days
GROW_DAYS_PER_Q = 8.0  # ...plus this many days per unit of quality
QUALITY_W = 0.6       # weight of quality in the ranking score
GROWTH_W = 1.0        # weight of the growth rate in the ranking score
FIT_W = 0.3           # weight of the log-fit R^2: steady growers outrank noisy ones
PEAK_DROP_W = 2.0     # penalty when the last day fell far below the recent peak
BREAKOUT = 100000
ELIGIBLE_MAX = 25000
MAX_PICKS = 10


def log_slope(points):
    """Least-squares slope of log(value) against day index."""
    if len(points) < 2:
        return 0.0
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    den = sum((p[0] - mx) ** 2 for p in points)
    if den == 0:
        return 0.0
    return sum((p[0] - mx) * (p[1] - my) for p in points) / den


def winsorize(daily):
    """Cap each day at 3x the mean of the previous 3 nonzero days.

    A genuine exponential climb rises gradually, so its days stay under
    the cap; a one-day spike (e.g. 30x the usual level) gets cut down to
    the local level and cannot inflate the growth estimate.
    """
    out = []
    prev = []
    for v in daily:
        if v > 0 and len(prev) >= 2:
            m = sum(prev[-3:]) / len(prev[-3:])
            if m > 0 and v > 3 * m:
                v = 3 * m
        out.append(v)
        if v > 0:
            prev.append(v)
    return out


def fit_r2(points):
    """R^2 of the log-linear fit: how steady the growth is (0..1)."""
    if len(points) < 3:
        return 0.0
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    den = sum((p[0] - mx) ** 2 for p in points)
    if den == 0:
        return 0.0
    b = sum((p[0] - mx) * (p[1] - my) for p in points) / den
    a = my - b * mx
    ss_tot = sum((p[1] - my) ** 2 for p in points)
    if ss_tot == 0:
        return 0.0
    ss_res = sum((p[1] - (a + b * p[0])) ** 2 for p in points)
    return max(0.0, 1.0 - ss_res / ss_tot)


def quality(game):
    """Staying power, ~1.0 for a good game: favorites share + session length."""
    visits = game.get("visits") or 0
    fav = (game.get("favorites") or 0) / visits if visits else 0.0
    sess = game.get("avg_session_min") or 0.0
    return (min(fav / 0.08, 1.5) + min(sess / 20.0, 1.5)) / 2.0


def score_game(game):
    """Return (ranking score, projected visits after 30 days)."""
    daily = game.get("daily_visits") or []
    clean = winsorize(daily)
    nz = [v for v in clean if v > 0]
    if not nz:
        return -9.0, 0.0
    # Recent level: mean of the last three nonzero days.
    level = sum(nz[-3:]) / len(nz[-3:])
    points = [(i, math.log(v)) for i, v in enumerate(clean) if v > 0]
    rate = log_slope(points)
    # Blend in the first-week vs second-week mean growth; this is much
    # less sensitive to a single noisy day than the point fit alone.
    if len(nz) >= 7:
        first = sum(nz[:7]) / 7.0
        second = sum(nz[-7:]) / 7.0
        if first > 0 and second > 0:
            rate = 0.6 * rate + 0.4 * (math.log(second / first) / 7.0)
    q = quality(game)
    if len(nz) <= 3:
        # A launch with only a few days of history: its observed slope
        # is mostly noise, so lean on a quality-based growth prior.
        if len(nz) >= 2 and nz[0] > 0:
            observed = math.log(nz[-1] / nz[0]) / max(1, len(nz) - 1)
            observed = max(-0.1, min(0.35, observed))
        else:
            observed = 0.0
        rate = 0.4 * observed + 0.6 * (0.05 + 0.09 * q)
    rate = max(-0.03, min(0.32, rate))
    # Growth is assumed to compound for D days, then hold flat at the
    # peak level; better-quality games hold their growth longer.
    days = min(30.0, GROW_DAYS_BASE + GROW_DAYS_PER_Q * q)
    future = 0.0
    for k in range(1, 31):
        future += level * math.exp(rate * min(k, days))
    projected = (game.get("visits") or 0) + future
    score = (math.log(max(projected, 1) / float(BREAKOUT))
             + QUALITY_W * q + GROWTH_W * max(rate, 0.0))
    if len(nz) >= 5:
        # A steady exponential climb (high R^2) is more likely to keep
        # compounding than a jagged one with the same average slope.
        score += FIT_W * fit_r2(points)
        # A spike that already peaked and is falling (last day far below
        # the last week's peak) is a fading spike, not a breakout: the
        # winsorized slope still looks positive, so discount it here.
        peak = max(nz[-7:])
        drop = nz[-1] / peak if peak > 0 else 1.0
        if drop < 0.7:
            score -= PEAK_DROP_W * (0.7 - drop)
            projected *= 0.6 + 0.4 * drop
    return score, projected


def platform_slope(games):
    """Median log-slope of the established games (>= 25k visits).

    This is the platform's background drift for the week: clearly
    negative in a week where nothing breaks out, near zero in a normal
    week, clearly positive in a viral week.
    """
    slopes = []
    for g in games:
        if (g.get("visits") or 0) >= ELIGIBLE_MAX:
            daily = g.get("daily_visits") or []
            pts = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0]
            slopes.append(log_slope(pts))
    if not slopes:
        return 0.0
    slopes.sort()
    return slopes[len(slopes) // 2]


def rank(snapshot):
    games = snapshot.get("games") or []
    plat = platform_slope(games)
    scored = []
    for g in games:
        if (g.get("visits") or 0) >= ELIGIBLE_MAX:
            continue
        s, projected = score_game(g)
        scored.append((s, projected, g.get("id")))
    # Deterministic order: score, then projection, then id.
    scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
    if plat < DEAD_PLAT:
        # A week where nothing breaks out: any pick scores 0, only an
        # empty list scores. The platform drift is the tell.
        return []
    if plat > VIRAL_PLAT:
        # A viral week has more breakouts than slots; fill all 10 with
        # the best-ranked games, even speculative ones.
        return [gid for _, _, gid in scored[:MAX_PICKS]]
    limit = 7 if plat > QUIET_PLAT else 4
    picks = [gid for _, proj, gid in scored if proj >= BREAKOUT][:limit]
    if not picks and scored and plat >= QUIET_PLAT:
        # Nothing clears the bar, but this is not a dead week: take the
        # single strongest candidate if it is at least close.
        if scored[0][1] >= 60000:
            picks = [scored[0][2]]
    return picks


def main():
    in_dir = INPUT_DIR
    out_dir = OUTPUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return 0
    for name in names:
        if not name.endswith(".in"):
            continue
        in_path = os.path.join(in_dir, name)
        out_path = os.path.join(out_dir, name[:-3] + ".out")
        try:
            with open(in_path, "r", encoding="utf-8") as f:
                snapshot = json.load(f)
        except (OSError, ValueError):
            snapshot = {"games": []}
        ranked = rank(snapshot)
        text = json.dumps({"ranked": ranked}, separators=(",", ":"))
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
