#!/usr/bin/env python3
"""Collect a language-history series from the commits that already exist.

Usage:
    scripts/backfill.py -o DIR [-n POINTS] [-d DAYS] [-- TOKEI_ARGS...]

Rather than counting commits (which says nothing about the calendar: a busy
week can hold a year's worth of commits, and a quiet project none), this
samples by *time*. It asks git for the newest commit of each bucket of the
requested span, so the resulting chart is evenly spread over the calendar no
matter how many commits happened when.

The span is chosen automatically: the whole history when it is shorter than
--days, otherwise the last --days. Density adapts in the same way: short
histories get a bucket per day, long ones per week or month, so ~POINTS is
always produced without hand-tuning.

Exit codes: 0 ok, 1 failure, 2 nothing countable.
"""

import argparse
import datetime
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# (bucket width in days, label) from finest to coarsest. Hours are included
# because a project a few days old would otherwise yield only a handful of
# points no matter how many commits it has.
BUCKETS = [(1 / 24, "hour"), (6 / 24, "6 hours"), (1, "day"), (7, "week"),
           (30, "month"), (91, "quarter")]


def git(*args, cwd=None):
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"git {' '.join(args)} failed")
    return res.stdout


def commit_times(rev, repo):
    """(sha, committer datetime) for each commit, newest first."""
    out = git("log", "--format=%H %ct", rev, "--", cwd=repo)
    rows = []
    for line in out.splitlines():
        sha, stamp = line.split()
        rows.append((sha, datetime.datetime.fromtimestamp(int(stamp), datetime.timezone.utc)))
    return rows


def choose_bucket(rows, days, points):
    """Finest bucket width that still yields at most `points` points."""
    newest = rows[0][1]
    oldest = rows[-1][1]
    span = (newest - oldest).total_seconds() / 86400
    if days is not None:
        span = min(span, days)

    for width, label in BUCKETS:
        if span / width <= points:
            return width, label
    return BUCKETS[-1]


def sample(rows, width_days, days):
    """Newest commit per bucket, oldest bucket first."""
    newest = rows[0][1]
    cutoff = None
    if days is not None:
        cutoff = newest - datetime.timedelta(days=days)

    picked = {}
    for sha, when in rows:  # newest first
        if cutoff and when < cutoff:
            break
        # Bucket index counted back from the newest commit, so the last bucket
        # always contains HEAD and the curve ends where the repository is now.
        age = (newest - when).total_seconds() / 86400
        index = int(age // width_days)
        if index not in picked:  # first seen for a bucket == newest in it
            picked[index] = (sha, when)

    return [picked[i] for i in sorted(picked, reverse=True)]


def main(argv):
    if "--" in argv:
        i = argv.index("--")
        own, tokei_args = argv[:i], argv[i + 1:]
    else:
        own, tokei_args = argv, []

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", required=True, metavar="DIR")
    parser.add_argument("-n", "--points", type=int, default=30,
                        help="target number of points (default: 30)")
    parser.add_argument("-d", "--days", type=int, default=None,
                        help="only cover this many days back (default: whole history)")
    parser.add_argument("--rev", default="HEAD", help="history to walk (default: HEAD)")
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_WORKSPACE") or os.getcwd(),
        help="repository to read history from (default: $GITHUB_WORKSPACE or cwd); "
             "set explicitly because the scripts usually live in a nested clone",
    )
    opts = parser.parse_args(own)

    if opts.points < 1:
        print("backfill: --points must be positive", file=sys.stderr)
        return 1

    try:
        rows = commit_times(opts.rev, opts.repo)
    except RuntimeError as err:
        print(f"backfill: {err}", file=sys.stderr)
        return 1
    if not rows:
        print("backfill: no commits found", file=sys.stderr)
        return 1

    width, label = choose_bucket(rows, opts.days, opts.points)
    chosen = sample(rows, width, opts.days)
    if not chosen:
        print("backfill: nothing to sample", file=sys.stderr)
        return 1

    span_start = chosen[0][1].strftime("%Y-%m-%d")
    span_end = chosen[-1][1].strftime("%Y-%m-%d")
    print(
        f"backfill: {len(chosen)} points, one per {label}, {span_start} .. {span_end}",
        file=sys.stderr,
    )

    collect = os.path.join(HERE, "collect.py")
    counted = 0
    for i, (sha, when) in enumerate(chosen, 1):
        print(f"[{i}/{len(chosen)}] {sha[:7]} {when:%Y-%m-%d}", file=sys.stderr)
        res = subprocess.run(
            [sys.executable, collect, "-o", opts.output, "-r", sha, "--", *tokei_args],
            capture_output=True, text=True, cwd=opts.repo,
        )
        if res.returncode == 0:
            counted += 1
        elif res.returncode == 2:
            # Early commits may predate any source; that is a legitimate point.
            print("    no source files here, skipping", file=sys.stderr)
        else:
            print(f"    failed: {res.stderr.strip()}", file=sys.stderr)

    print(f"backfill: collected {counted} of {len(chosen)}", file=sys.stderr)
    return 0 if counted else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
