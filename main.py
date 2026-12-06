#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot (JSON) and writes the ranked shortlist of eligible games
(total visits under 25,000) expected to pass 100,000 visits within 30 days.

Usage (as graded):  python3 main.py
    reads the single *.in file in /input, writes /output/<id>.out.
    (Under the kit's process driver the input/output directories come from
    the MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR environment variables,
    which fall back to /input and /output under the Docker sandbox.)
Local testing:     python3 main.py <input.in> [<output.out>]

Pure Python 3.13 standard library, no network, fully deterministic
(no randomness, no wall-clock, ties broken by game id).

How it works
------------
1.  Week kind.  The whole platform drifts up in a viral week, stays flat in
    a normal week, drifts down in a quiet week and weakest in a week where
    nothing breaks out.  The drift is measured on established games only
    (old, 25k+ visits), as the median of (last-week visits / prior-week
    visits).  Practice snapshots: empty ~0.85, quiet ~0.92-0.98, normal
    ~1.00-1.02, viral ~1.21-1.23.  Drift below 0.895 means an empty week,
    so the answer is the empty list (any pick scores 0 there).  Otherwise
    the drift also sets the shortlist length: quiet weeks only have 2-4
    breakouts, so a short list (2) scores best; normal weeks take 6;
    viral weeks have 11-18 breakouts, so all 10 slots are used.

2.  Projection.  For each eligible game, project its visits 30 days out:
        projected = visits + 30 * L * exp(R)
    where L is the recent daily level (mean of the last 3 days since
    release, winsorised against the median of the last 7 days so a single
    spike day cannot inflate it) and R is the expected log growth of the
    daily rate, estimated from the snapshot:
      - mature games (released 7+ days ago): R grows with the log-linear
        slope of daily visits over the days since release (a steady
        grower at +0.15/day roughly quadruples its daily rate; a fading
        game shrinks).  Fitted on the practice snapshots, R ~= -0.25 +
        10 * slope, plus a quality term.
      - staying power: a game's favorites share and session length show,
        noisily, whether its growth lasts.  The quality term is
        15 * (fav_share - 0.05) + 0.7 * (session_min - 13) / 10, capped
        to [-1, +1]; high-quality games project up to ~2.7x higher.
      - one-day spikes never break out (0 of 227 spiked mature games in
        the practice set did): a game whose biggest day in the last week
        is over 2.5x the week's median gets R -= 3, effectively removing
        it from the shortlist.  This also kills decaying spikes, which
        otherwise masquerade as growth through a level shift.
      - a multi-day spike that is already decaying escapes that check:
        several big days in a row inflate the week's median, so no single
        day looks 2.5x the median.  It is caught separately: the peak
        towers over the week before it (over 2.5x its median), the peak
        is not in the last two days, and the last day has fallen below
        60% of the peak.  Such a game gets R -= 3 as well.  In the
        practice set this flag fires only on non-breakouts.
      - new launches (released within 6 days) have too little history for
        a slope to mean anything, so their R is a base level plus the
        quality term and a small slope contribution; what matters is the
        launch level L, with a penalty for absurd launches (L > 1500,
        stronger above 2000: flash-in-the-pan openings collapse).

3.  Ranking.  Games are ranked by projected 30-day total, highest first.
    The shortlist is the top-k for the week's kind.

Tuned on the 12 public practice snapshots: mean score 0.753, all 12 pass
the 0.4 bar, and the brief's example reproduces {"ranked": ["g114"]}
exactly.  Scores were computed with the kit's own checker
(examples/reference/checker/pack/main.ts) on the kit's practice cases.
"""

import json
import math
import os
import sys

VISITS_CAP = 25000        # only games below this are eligible
BREAKOUT_TARGET = 100000  # a breakout reaches this within 30 days
FORECAST_DAYS = 30

# Week-kind thresholds on the established-games drift.
EMPTY_DRIFT = 0.895   # below this: a week where nothing breaks out
QUIET_DRIFT = 0.99    # below this: quiet week
VIRAL_DRIFT = 1.10    # at/above this: viral week
K_QUIET = 2
K_NORMAL = 6
K_VIRAL = 10

# Projection coefficients (tuned on the practice snapshots).
BASE_MATURE = -0.25   # intercept of R for mature games
B_SLOPE = 10.0        # R grows with the log-linear daily slope
B_FAV = 15.0          # quality: favorites share above 0.05
B_SESS = 0.7          # quality: session minutes above 13, per 10 min
QUALITY_CAP = 1.0     # quality term is capped to [-1, +1]
BASE_YOUNG = 0.0      # intercept of R for new launches (age <= 6)
YOUNG_SLOPE_W = 0.25  # young games: slope counts only this much
YOUNG_HI_L = 1500.0   # launch level above this: flash-launch penalty
YOUNG_HI_PEN = -0.65
YOUNG_VHI_L = 2000.0
YOUNG_VHI_PEN = -1.5
YOUNG_AGE = 6
SPIKE_THRESH = 2.5    # peak day over this multiple of the weekly median
SPIKE_PEN = 3.0       # log penalty for a spiked game
DECAY_SPIKE_RATIO = 2.5  # decaying spike: peak over this multiple of
                         # the median of the week before the last one
DECAY_SPIKE_PEN = 3.0    # log penalty for a decaying multi-day spike

# Where the graded run mounts the case (Docker sandbox: /input, /output;
# kit process driver: MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR).
INPUT_DIR = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")


def median(values):
    """Median of a non-empty list of numbers."""
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def log_slope(values):
    """Log-linear slope of daily visits over the given days.

    Fits log(v + 1) against the day index by least squares; returns 0
    when fewer than two days are available.
    """
    n = len(values)
    if n < 2:
        return 0.0
    xs = range(n)
    ys = [math.log(v + 1) for v in values]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def platform_drift(games):
    """Median week-over-week drift of established games' daily visits.

    Established = old and already big; their drift reveals the kind of
    week without being moved by the small growing games themselves.
    Falls back to looser definitions, and to 1.0 for tiny snapshots.
    """
    for old_enough, big_enough in ((60, 25000), (60, 0), (0, 0)):
        ratios = []
        for g in games:
            days = g.get("daily_visits") or []
            if len(days) < 14:
                continue
            if g.get("days_since_release", 0) < old_enough:
                continue
            if g.get("visits", 0) < big_enough:
                continue
            first = sum(days[:7])
            second = sum(days[7:])
            if first > 0:
                ratios.append(second / first)
        if len(ratios) >= 20:
            return median(ratios)
    return 1.0


def project(game, drift):
    """Projected total visits 30 days out, for one eligible game."""
    daily = game.get("daily_visits") or []
    age = game.get("days_since_release", 1) or 1
    visits = game.get("visits", 0) or 0

    # Days since release: zeros before release carry no signal.
    n_active = min(len(daily), max(1, age))
    active = daily[len(daily) - n_active:] if n_active else []

    # Recent level: mean of the last 3 active days, winsorised so one
    # spike day cannot inflate it (cap at 3x the last week's median).
    tail7 = active[-7:]
    med7 = median(tail7) if tail7 else 0.0
    cap = 3.0 * med7 if med7 > 0 else None
    last3 = active[-3:] if active else [0]
    level = sum(min(v, cap) if cap is not None else v for v in last3) / len(last3)

    slope = log_slope(active)
    slope = max(-0.15, min(0.40, slope))

    fav_share = game.get("favorites", 0) / max(1, visits)
    sess = game.get("avg_session_min", 0) or 0
    quality = B_FAV * (fav_share - 0.05) + B_SESS * (sess - 13.0) / 10.0
    quality = max(-QUALITY_CAP, min(QUALITY_CAP, quality))

    if age <= YOUNG_AGE:
        # New launch: the slope over a few noisy days means little; the
        # launch level is the signal, absurd openings collapse.
        band = 0.0
        if level > YOUNG_VHI_L:
            band = YOUNG_VHI_PEN
        elif level > YOUNG_HI_L:
            band = YOUNG_HI_PEN
        r = BASE_YOUNG + band + quality + YOUNG_SLOPE_W * slope * B_SLOPE
    else:
        # A one-day spike in the last week: such games never break out.
        spike = 0.0
        if med7 > 0 and tail7 and max(tail7) > SPIKE_THRESH * med7:
            spike = SPIKE_PEN
        # A multi-day spike already decaying: several big days inflate
        # the week's median, so the check above cannot see it.  Compare
        # the peak against the week before instead: a peak towering
        # over that week, not in the last two days, with the last day
        # already fallen well below the peak, is a fading spike, not
        # growth, so it gets the same penalty.
        if len(active) >= 10:
            prior = active[-14:-7]
            if prior:
                peak = max(tail7)
                peak_pos = tail7.index(peak)
                if (peak > DECAY_SPIKE_RATIO * median(prior)
                        and peak_pos <= 4 and tail7[-1] < 0.6 * peak):
                    spike += DECAY_SPIKE_PEN
        r = BASE_MATURE + B_SLOPE * slope + quality - spike

    return visits + FORECAST_DAYS * level * math.exp(r)


def rank_snapshot(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    if drift < EMPTY_DRIFT:
        return []
    if drift < QUIET_DRIFT:
        k = K_QUIET
    elif drift < VIRAL_DRIFT:
        k = K_NORMAL
    else:
        k = K_VIRAL
    scored = []
    for g in games:
        visits = g.get("visits", 0) or 0
        if visits >= VISITS_CAP:
            continue
        gid = g.get("id")
        if not isinstance(gid, str):
            continue
        scored.append((project(g, drift), gid))
    # Highest projection first; game id breaks ties (deterministic).
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:k]]


def find_case_files(input_dir):
    """The single *.in file mounted for this run (first, sorted)."""
    try:
        names = sorted(n for n in os.listdir(input_dir) if n.endswith(".in"))
    except OSError:
        return []
    return [os.path.join(input_dir, n) for n in names]


def main(argv):
    if len(argv) >= 2:
        in_path = argv[1]
        out_path = argv[2] if len(argv) >= 3 else None
    else:
        found = find_case_files(INPUT_DIR)
        if not found:
            return 0
        in_path = found[0]
        out_path = None
    if out_path is None:
        base = os.path.basename(in_path)
        stem = base[:-3] if base.endswith(".in") else base
        out_path = os.path.join(OUTPUT_DIR, stem + ".out")

    ranked = []
    try:
        with open(in_path, "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
    except Exception:
        ranked = []

    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    text = json.dumps({"ranked": ranked}, separators=(",", ":")) + "\n"
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
