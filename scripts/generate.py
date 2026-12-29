#!/usr/bin/env python3
"""Render a self-contained HTML chart of language statistics over time.

Usage:
    scripts/generate.py [-o FILE] [SNAPSHOT_DIR...]

Reads every *.json written by scripts/collect.py (default: ./history), sorts
the snapshots by commit date, and produces one HTML file with the data embedded.
Standard library only; no network access at build or view time.
"""

import argparse
import datetime
import glob
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "assets", "template.html")
PLACEHOLDER = "/*__TOKIE_HISTORY_DATA__*/null"

# Colours for languages that recur in tokei output; anything else is placed on
# a golden-angle hue wheel, ordered by size so neighbours get distant hues.
KNOWN_COLOURS = {
    "Ada": "#02f88c",
    "Assembly": "#6e4c13",
    "C": "#555555",
    "C#": "#178600",
    "C++": "#f34b7d",
    "Clojure": "#db5855",
    "CoffeeScript": "#244776",
    "Common Lisp": "#3fb68b",
    "Crystal": "#000100",
    "CSS": "#563d7c",
    "Dart": "#00b4ab",
    "Elixir": "#6e4a7e",
    "Elm": "#60b5cc",
    "Erlang": "#b83998",
    "Fortran": "#4d41b1",
    "Go": "#00add8",
    "Groovy": "#4298b8",
    "Haskell": "#5e5086",
    "HTML": "#e34c26",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "Julia": "#a270ba",
    "Kotlin": "#a97bff",
    "Lua": "#000080",
    "Makefile": "#427819",
    "Markdown": "#083fa1",
    "Nix": "#7e7eff",
    "Objective-C": "#438eff",
    "OCaml": "#ef7a08",
    "Perl": "#0298c3",
    "PHP": "#4f5d95",
    "PowerShell": "#012456",
    "Python": "#3572a5",
    "R": "#198ce7",
    "Racket": "#3c5caa",
    "Ruby": "#701516",
    "Rust": "#dea584",
    "Scala": "#c22d40",
    "Scheme": "#1e4aec",
    "SCSS": "#c6538c",
    "Shell": "#89e051",
    "SQL": "#e38c00",
    "Svelte": "#ff3e00",
    "Swift": "#f05138",
    "TOML": "#9c4221",
    "TypeScript": "#3178c6",
    "Vue": "#41b883",
    "XML": "#0060ac",
    "YAML": "#cb171e",
    "Zig": "#ec915c",
}


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def load_snapshots(dirs):
    snapshots = []
    for directory in dirs:
        if not os.path.isdir(directory):
            warn(f"missing directory: {directory}")
            continue
        for path in sorted(glob.glob(os.path.join(directory, "*.json"))):
            try:
                with open(path, encoding="utf-8") as f:
                    snap = json.load(f)
                if not isinstance(snap.get("count", {}).get("Total"), dict):
                    raise ValueError("no 'count.Total'")
            except (OSError, ValueError) as err:
                warn(f"{path}: {err}")
                continue
            snap["_file"] = path
            snapshots.append(snap)
    return snapshots


def parse_date(value):
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def build_points(snapshots):
    # A tree stored twice (worktree snapshot + by-ref snapshot) is one point.
    seen = set()
    points = []
    for snap in sorted(snapshots, key=lambda s: (parse_date(s.get("date")), s["_file"])):
        total = snap["count"]["Total"]
        key = (
            # Snapshots without a ref cannot be told apart by totals alone.
            snap.get("ref") or snap["_file"],
            total.get("code", 0),
            total.get("lines", 0),
            total.get("comments", 0),
            total.get("blanks", 0),
        )
        if key in seen:
            continue
        seen.add(key)

        # Tokei counts each file once per language it contains (a .md file's
        # fenced Rust code adds to both Markdown and Rust) and reports nested
        # counts under `children`. Use its per-language statistics as-is: they
        # are what people mean by "lines of Rust". The sum may exceed Total.
        languages = {}
        for name, stats in snap["count"].items():
            if name == "Total" or not isinstance(stats, dict):
                continue
            if not isinstance(stats.get("code"), int):
                continue
            languages[name] = {
                k: int(stats.get(k, 0)) for k in ("code", "comments", "blanks")
            }

        points.append({
            "ref": snap.get("ref", ""),
            "date": snap.get("date", ""),
            "subject": snap.get("commit_subject", ""),
            "languages": languages,
        })

    points.sort(key=lambda p: parse_date(p["date"]))
    return points


def colour_for(language, index):
    if language in KNOWN_COLOURS:
        return KNOWN_COLOURS[language]
    hue = (index * 137.508) % 360
    return f"hsl({hue:.0f} 62% 55%)"


def get_data(dirs):
    snapshots = load_snapshots(dirs)
    if not snapshots:
        raise SystemExit("error: no snapshots found; run scripts/collect.py first")
    points = build_points(snapshots)
    if not points:
        raise SystemExit("error: every snapshot looked like a duplicate")

    # Order by peak size so colours, legend and stacking stay stable.
    peak = {}
    for point in points:
        for name, stats in point["languages"].items():
            peak[name] = max(peak.get(name, 0), stats["code"])
    languages = sorted(peak, key=lambda n: (-peak[n], n))

    return {
        "generated": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "languages": [{"name": n, "colour": colour_for(n, i)} for i, n in enumerate(languages)],
        "points": points,
    }


def render(dirs, output):
    data = get_data(dirs)
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    if PLACEHOLDER not in template:
        raise SystemExit(f"error: {TEMPLATE} has no placeholder {PLACEHOLDER}")

    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = template.replace(PLACEHOLDER, payload)

    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    tmp = output + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, output)

    last = data["points"][-1]
    print(
        f"generate: {output} — {len(data['points'])} points, "
        f"{len(data['languages'])} languages, last {last['ref']} {last['date']}",
        file=sys.stderr,
    )


def main(argv):
    parser = argparse.ArgumentParser(description="Render history data to HTML.")
    parser.add_argument("-o", "--output", default=os.path.join(ROOT, "index.html"))
    parser.add_argument("dirs", nargs="*", metavar="SNAPSHOT_DIR",
                        help=f"default: {os.path.join(ROOT, 'history')}")
    opts = parser.parse_args(argv)
    dirs = opts.dirs or [os.path.join(ROOT, "history")]
    render(dirs, opts.output)


if __name__ == "__main__":
    main(sys.argv[1:])
