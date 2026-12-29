#!/usr/bin/env python3
"""Collect one point of history with tokei.

Usage:
    scripts/collect.py -o DIR [-r REF] [-- TOKEI_ARGS...]

Options:
    -o, --output DIR   directory that receives <timestamp>.json (required)
    -r, --ref REF      git ref to count without touching the worktree
                       (default: the working tree)
    --                 everything after it is passed to tokei verbatim
                       (e.g. -- --exclude vendor --hidden)

Environment:
    TOKEI              tokei binary (default: tokei)

Exit codes: 0 ok, 1 usage/tokei failure, 2 nothing to count (no files).
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile


def split_tokei_args(argv):
    """Cut argv at the first `--`; the rest goes to tokei untouched."""
    if "--" in argv:
        i = argv.index("--")
        return argv[:i], argv[i + 1 :]
    return argv, []


def git(*args, cwd=None, check=True):
    res = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
    )
    if check and res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "git command failed")
    return res.stdout.strip()


def count(tokei, tokei_args, cwd):
    """Run tokei and return its parsed json, or None when it printed nothing."""
    res = subprocess.run(
        [tokei, "-o", "json", "--no-ignore-parent", *tokei_args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if not res.stdout.strip():
        return None
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as err:
        raise RuntimeError(f"tokei produced invalid json: {err}") from err


def main(argv):
    own, tokei_args = split_tokei_args(argv)
    parser = argparse.ArgumentParser(add_help=True, description=__doc__)
    parser.add_argument("-o", "--output", required=True, metavar="DIR")
    parser.add_argument("-r", "--ref", metavar="REF")
    opts = parser.parse_args(own)

    tokei = os.environ.get("TOKEI", "tokei")
    if shutil.which(tokei) is None:
        print(f"collect: tokei not found: {tokei}", file=sys.stderr)
        return 1

    try:
        toplevel = git("rev-parse", "--show-toplevel")
    except (RuntimeError, FileNotFoundError):
        print("collect: must be run inside a git repository", file=sys.stderr)
        return 1
    repo = os.path.basename(toplevel)

    tmp = None
    try:
        if opts.ref:
            try:
                commit = git("rev-parse", "--verify", "--quiet", f"{opts.ref}^{{commit}}")
            except RuntimeError:
                print(f"collect: unknown ref: {opts.ref}", file=sys.stderr)
                return 1
            tmp = tempfile.mkdtemp(prefix="tokie-history-")
            archive = subprocess.run(
                ["git", "archive", "--format=tar", commit],
                cwd=toplevel, capture_output=True, check=True,
            )
            subprocess.run(["tar", "-x", "-C", tmp], input=archive.stdout, check=True)
            tree = tmp
        else:
            commit = git("rev-parse", "--verify", "--quiet", "HEAD", check=False)
            tree = toplevel

        data = count(tokei, tokei_args, tree)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)

    total = (data or {}).get("Total") or {}
    if not isinstance(total, dict) or total.get("code", 0) <= 0:
        # Exit 2 (not the 1 that sys.exit(str) uses) so callers can tell
        # "nothing to count" from "something went wrong".
        print("collect: no source files counted, nothing to store", file=sys.stderr)
        return 2

    # A tree equal to a commit keeps that commit's date, so snapshots may be
    # re-created in any order and still describe the right point in time.
    if commit:
        # %cI keeps the committer's own offset, which sorts wrongly against
        # other timezones as a string; normalise to UTC so every snapshot is
        # directly comparable and sorts chronologically.
        date = git("log", "-1", "--format=%cI", commit, cwd=toplevel)
        date = (
            datetime.datetime.fromisoformat(date)
            .astimezone(datetime.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        subject = git("log", "-1", "--format=%s", commit, cwd=toplevel)
    else:
        date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        subject = ""

    version = subprocess.run(
        [tokei, "--version"], capture_output=True, text=True, check=False
    ).stdout.split()
    version = next((tok for tok in version if tok[:1].isdigit()), "")

    snapshot = {
        "schema": 1,
        "repo": repo,
        "ref": commit[:7],
        "date": date,
        "commit_subject": subject,
        "tokei_version": version,
        "count": data,
    }

    # Microseconds in the name keep several collections in one second apart.
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%M%S%fZ")
    os.makedirs(opts.output, exist_ok=True)
    path = os.path.join(opts.output, f"{stamp}.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    os.replace(path + ".tmp", path)

    print(f"collect: wrote {path} ({total['code']} lines of code)", file=sys.stderr)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
