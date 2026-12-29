# tokie-history

Track how the languages in a repository change over time, using
[tokei](https://github.com/XAMPPRocky/tokei) counts, and render it as one
self-contained HTML page with an interactive stacked chart.

```
snapshots (history/*.json)  ->  scripts/generate.py  ->  index.html
```

- **No dependencies.** Python standard library only for the tooling; the page
  is plain HTML/CSS/JavaScript with no CDN, no build step and no network calls.
- **History is data, not side effects.** Each snapshot is a compressed
  `tokei -o json` result plus the commit it describes, so the page can be
  rebuilt at any time and points stay in commit-date order.
- **Works on any repo.** Snapshots are taken from a git ref without touching
  the working tree, so the same script can chart any project you can `git
  archive`.

## Requirements

- `tokei` (any version with json support)
- `git`
- Python 3.8+

## Usage

Collect a snapshot of the current working tree:

```sh
scripts/collect.py -o history
```

Collect the last snapshot of each month for the past year:

```sh
git log --reverse --format='%H %cI' --since='1 year ago' |
{
    seen=""
    while read -r hash date; do
        key=${date:0:7}          # YYYY-MM
        [ "$key" = "$seen" ] && last=$hash && continue
        [ -n "$seen" ] && scripts/collect.py -o history -r "$last"
        seen=$key; last=$hash
    done
    [ -n "$seen" ] && scripts/collect.py -o history -r "$last"
}
```

Or sample every 100th commit:

```sh
git rev-list --reverse HEAD | awk 'NR % 100 == 1' |
while read -r hash; do
    scripts/collect.py -o history -r "$hash"
done
```

Then build the page:

```sh
scripts/generate.py            # -> index.html
open index.html
```

### Options

`scripts/collect.py`

| flag | meaning |
| --- | --- |
| `-o DIR` | where to write `history/<ISO-timestamp>.json` (required) |
| `-r REF` | count a committed tree instead of the working tree |
| `-- ARGS…` | passed to `tokei` verbatim, e.g. `-- --exclude vendor --hidden` |

Exit code `2` means the tree had no countable source files; nothing is written,
so an empty repository does not add a zero point to the chart.

`scripts/generate.py`

| flag | meaning |
| --- | --- |
| `-o FILE` | output path (default `index.html`) |
| dirs… | snapshot directories (default `history/`) |

## Snapshots

One file per collection, named by collection time (UTC). Every snapshot is
self-describing:

```json
{
  "schema": 1,
  "repo": "my-project",
  "ref": "a1b2c3d",
  "date": "2026-12-29T21:37:00+08:00",
  "commit_subject": "Add the parser",
  "tokei_version": "15.0.0",
  "count": { "Rust": { "code": 1, "comments": 0, "blanks": 0, "reports": [] }, "Total": {} }
}
```

`date` is the committer date of `ref`, not the time of collection. Commits are
what the chart is about, so points stay in the right order even when
snapshots are collected out of order or re-collected later.

Two snapshots with the same `ref` and the same totals are collapsed into one
point, so a worktree snapshot of a commit already stored by ref will not
produce a duplicate step in the chart.

## Reading the numbers

tokei counts a file once per language it contains: fenced Rust inside
`README.md` adds to both `Markdown` and `Rust`, and the raw nested counts
appear under `children`. The chart uses tokei's per-language statistics as-is,
so the sum of languages can be larger than tokei's `Total`. That is intended —
"lines of Rust" should not depend on where the Rust lives.

A language is drawn from its `code` lines; `comments` and `blanks` are listed
in the table for the latest snapshot.

## Chart

- Stacked areas, largest language at the bottom; hover (or tap, on touch
  screens) for an exact breakdown at any point.
- **Lines / Share %** switches between absolute values and percentage of all
  code in the repository.
- Click a legend entry to toggle a language, or use *Top N* to keep the chart
  readable on repositories with many languages.
- Colours follow the usual GitHub language colours where one exists;
  everything else is assigned a stable hue by rank.

The HTML embeds the data inline, so the file works from `file://`, from a
static host, or as a GitHub Pages artifact with no further setup.

## Keeping it up to date

Commit `index.html` and `history/` as often as you collect. A scheduled job can
do both:

```sh
scripts/collect.py -o history &&
scripts/generate.py &&
git add history index.html &&
git commit -m "history: $(date -u +%F)" &&
git push
```

If the snapshots grow large, put them in a separate branch rather than the
application history — `generate.py` accepts any directory.

## Layout

```
assets/template.html   page skeleton, styles and chart code
scripts/collect.py     snapshot one tokei run
scripts/generate.py    snapshots -> index.html
history/               snapshots (created on first collection)
```

## Licence

CC0 1.0 Universal — see [LICENSE](LICENSE).
