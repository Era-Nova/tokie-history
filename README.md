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

## GitHub Actions

`.github/workflows/tokei-history.yml` is a **reusable workflow**: any repository
can call it instead of copying these scripts around. Add one file to the
repository you want to chart:

```yaml
# .github/workflows/history.yml
name: history
on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  history:
    permissions:
      contents: write        # needed by commit: true
      pages: write           # needed by deploy-pages: true
      id-token: write        # needed by deploy-pages: true
    uses: yzqzss/tokie-history/.github/workflows/tokei-history.yml@main
    with:
      commit: true           # store history/ and the page back in the repo
      deploy-pages: true     # publish the page with GitHub Pages
```

That is the whole integration. The workflow checks out your code, counts it,
writes `history/<timestamp>.json`, renders `public/index.html`, commits the
result, and deploys the page. A rerun with no changes commits nothing.

Drop `deploy-pages` (and its two permissions) if you only want the chart stored
in the repository.

Permissions belong to the *calling* job: a reusable workflow can only narrow
what it is given, never grant itself more. Passing the workflow a token is what
lets it push; without `contents: write` it still counts and uploads artifacts,
but the commit step fails.

### Inputs

| input | default | meaning |
| --- | --- | --- |
| `tokei-version` | `15.0.0` | tokei release to use |
| `python-version` | `3.x` | interpreter for the scripts |
| `prebuilt` | `true` | download a prebuilt binary instead of building tokei |
| `ref` | `HEAD` | ref to count; a branch name lets a scheduled run follow that branch |
| `tokei-args` | | extra arguments for tokei, e.g. `--exclude vendor` |
| `history-path` | `history` | where snapshots are kept |
| `output-path` | `public/index.html` | where the page is written |
| `output-dir` | (derived) | directory published to Pages; defaults to `output-path`'s directory |
| `commit` | `false` | commit the snapshot and page back to the branch |
| `deploy-pages` | `false` | publish the page with the native GitHub Pages actions |
| `backfill` | `30` | on a first run, sample past commits so the chart starts with real history |
| `cache-history` | `true` | keep snapshots in the Actions cache instead of committing them |

### Where the history comes from

The chart is derived from git, so the first run does not start from a single
point. When no snapshots exist yet, the workflow samples the repository's own
commits, one per time bucket, working back from `HEAD`. Bucket width adapts to
the project: hourly for a few days of history, daily or weekly for a longer one,
so roughly `backfill` points are produced without tuning, and the curve always
ends at the current commit.

Where the snapshots live is a choice between two inputs:

- **`cache-history: true`** (default) keeps them in the Actions cache. Each run
  restores the latest history, adds the current commit and saves the result
  under a new key, so the curve accumulates without adding commits to the
  repository. Nothing needs `contents: write`. A cache entry is immutable, so
  the key includes the commit and `restore-keys` picks up the newest entry.
- **`commit: true`** writes `history/` into the repository instead. Use this if
  you want the data to be permanent and reviewable; a cache is evicted after
  seven days without access.

The two can be combined: the cache keeps runs fast, the commit keeps a durable
copy. With neither, every run starts from scratch and re-samples the same
commits.

Set `backfill: 0` to skip sampling and start from a single point.

### Outputs

| output | meaning |
| --- | --- |
| `snapshot` | path of the snapshot written by this run |
| `page` | path of the generated page |
| `lines` | total lines of code counted |
| `counted` | `false` when the tree had no countable files |
| `page-url` | live URL of the deployed page (empty when not deploying) |

Outputs let a later job do something with the result:

```yaml
jobs:
  history:
    permissions: { contents: write }
    uses: yzqzss/tokie-history/.github/workflows/tokei-history.yml@main
    with: { commit: true }

  badge:
    needs: history
    runs-on: ubuntu-latest
    steps:
      - run: echo "This repository has ${{ needs.history.outputs.lines }} lines of code"
```

### About installing tokei

tokei is not part of the GitHub-hosted runner images, and its own releases have
shipped no binaries since v12, so the workflow fetches a prebuilt build from
[QuickInstall](https://github.com/cargo-bins/cargo-quickinstall) (verified
working for v13–v15 on `linux-x86_64`). No Rust toolchain is needed and the
download takes about a second; the binary is cached between runs.

If a request cannot be served that way — an unusual platform, or a version with
no prebuilt build — the workflow builds from source only when `cargo` exists,
and otherwise fails with a clear message instead of quietly using a different
version. Set `prebuilt: false` to build from source on purpose.

### Scheduling

A push trigger captures each commit. For a time series on a quiet repository,
add a schedule to the calling workflow:

```yaml
on:
  schedule:
    - cron: "0 3 * * 1"   # Mondays
```

Pass `ref: main` in that case: a scheduled run starts from the default branch's
tip, and naming the branch keeps the counted tree explicit.

### Publishing to GitHub Pages

Set `deploy-pages: true` and grant two permissions in the calling job:

```yaml
jobs:
  history:
    permissions:
      contents: write   # commit: true
      pages: write      # deploy-pages: true
      id-token: write   # deploy-pages: true
    uses: yzqzss/tokie-history/.github/workflows/tokei-history.yml@main
    with:
      commit: true
      deploy-pages: true
```

Then, **once**, in the calling repository: *Settings → Pages → Build and
deployment → Source* must be **GitHub Actions**. Until it is, the deploy step
fails with a message about Pages not being configured for Actions.

This uses the native Pages flow — `upload-pages-artifact` in the `history` job,
`deploy-pages` in a separate `deploy` job with the `github-pages` environment.
The split is deliberate: deploying in the same job as the upload intermittently
fails with `Found 0 artifact(s)`.

The workflow publishes the directory containing `output-path` (so `public/` by
default), not the whole repository, so the snapshots in `history/` stay private.
Override with the `output-dir` input if your layout differs. The deployed URL
is returned in the `page-url` output.

**Permissions note:** a reusable workflow can only narrow what the caller
granted, never widen it. In particular `id-token: write` must be granted by the
calling job; the workflow's own `permissions` block cannot add it.

### Publishing somewhere else

If you would rather not use Pages, leave `deploy-pages` off and use the
artifacts or outputs instead: `needs.history.outputs.page` is the generated
file, and the `tokei-history` artifact contains both the page and the snapshots.

## Layout

```
assets/template.html              page skeleton, styles and chart code
scripts/collect.py                snapshot one tokei run
scripts/generate.py               snapshots -> index.html
scripts/lines.py                  print the total from a snapshot
.github/workflows/tokei-history.yml  reusable workflow for other repositories
history/                          snapshots (created on first collection)
```

## Licence

CC0 1.0 Universal — see [LICENSE](LICENSE).
