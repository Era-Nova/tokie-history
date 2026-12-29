#!/usr/bin/env python3
"""Print the lines of code recorded in a snapshot.

Usage:
    scripts/lines.py SNAPSHOT.json   # the file's own total
    scripts/lines.py history/        # the newest snapshot in the directory

Used by the GitHub Action to report totals without embedding Python in YAML.
"""

import glob
import json
import os
import sys


def newest(directory):
    files = sorted(glob.glob(os.path.join(directory, "*.json")))
    if not files:
        raise SystemExit(f"no snapshots in {directory}")
    return files[-1]


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__.strip())
    path = argv[0]
    if os.path.isdir(path):
        path = newest(path)
    try:
        with open(path, encoding="utf-8") as f:
            snapshot = json.load(f)
        print(snapshot["count"]["Total"]["code"])
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise SystemExit(f"lines: cannot read {path}: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
