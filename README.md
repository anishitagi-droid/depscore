# depscore

[![CI](https://github.com/anishitagi-droid/depscore/actions/workflows/ci.yml/badge.svg)](https://github.com/anishitagi-droid/depscore/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Find the files actually causing your bugs — not just the ones that look scary.**

Most static analysis tools tell you a file is complex. `depscore` tells you
whether that complexity is *costing you anything*, by cross-referencing:

1. **Complexity** — cyclomatic complexity, function size, nesting depth
2. **Churn** — commit frequency, author count, recency-weighted change activity
3. **Incidents** — bug-fix commits linked back to the issues they closed

...and produces a single risk-ranked list, like:

```
$ depscore report

Top risk files (last 12 months)
──────────────────────────────────────────────────────────────────────────
 #  File                        Risk  Bugs  Churn  Cx  Often changes with
──────────────────────────────────────────────────────────────────────────
 1  src/payments/reconciler.py  8.7   12    41     34  src/payments/api.py (9x)
 2  src/auth/token_refresh.py   7.9   9     29     21  src/auth/session.py (6x)
 3  src/ingest/csv_parser.py    6.4   7     18     27  src/ingest/schema.py (5x)
──────────────────────────────────────────────────────────────────────────
These 3 files (4% of the codebase) account for 61% of
bug-linked commits in the last 12 months.
```

"Often changes with" comes from a co-change graph built from real commit
history — files that tend to change together, so a refactor plan can
account for the file's actual blast radius, not just the file in isolation.

No dashboard, no "chat with your codebase" wrapper, no LLM in the loop.
Just a static-analysis pipeline you can run in CI or locally, with numbers
you can defend.

## Why this exists

Complexity metrics alone are noisy — plenty of complex files never break.
Churn alone is noisy — hot files aren't always risky, sometimes they're just
actively developed. Bug history alone is noisy — small sample sizes,
inconsistent commit messages.

Combined and weighted, they're a much better signal for "where should we
actually spend a refactor sprint."

## Install

```bash
git clone https://github.com/anishitagi-droid/depscore
cd depscore
pip install -e .
```

Requires Python 3.9+. Optional extras:

```bash
pip install -e ".[github]"   # for GitHub Issues linking
```

## Quickstart

```bash
# Run inside any git repo
cd /path/to/your/project
depscore report

# Limit to the last 6 months, top 15 files
depscore report --since "6 months ago" --top 15

# Link commits to GitHub issues for stronger incident signal
export GITHUB_TOKEN=ghp_xxx
depscore report --github-repo yourname/yourproject

# Machine-readable output for CI
depscore report --format json > risk.json
```

## How linking works

`depscore` connects commits to bugs with a **confidence score**, not a
binary yes/no — see [docs/methodology.md](docs/methodology.md) for the full
breakdown. Roughly:

| Link type | Example | Confidence |
|---|---|---|
| Direct | commit message contains `fixes #123` | 1.0 |
| Label-only | commit references issue #123, issue has `bug` label | 0.6 |

Only direct and label-only linking ship in v1. Indirect (PR-based) and
heuristic (timestamp/stack-trace) linking are both planned for v2 — see
[docs/methodology.md](docs/methodology.md).

## Scope of v1

- **Language:** Python only (more languages after the scoring model proves out)
- **Issue tracker:** GitHub only
- **Output:** CLI table, Markdown, JSON — no web UI yet
- **Linking:** direct + label-only only

## Project layout

```
depscore/
├── depscore/
│   ├── cli.py           # command-line entry point
│   ├── config.py         # .depscore.toml config file loading
│   ├── git_miner.py      # churn & commit history extraction
│   ├── complexity.py     # per-file complexity scoring (via radon)
│   ├── ignore.py         # .depscoreignore filtering (generated/vendored files)
│   ├── issue_linker.py   # commit → issue linking + confidence
│   ├── graph.py          # file nodes + co-change edges
│   ├── scoring.py        # normalization + composite risk score
│   └── report.py         # table / markdown / json rendering
├── tests/
├── docs/
│   └── methodology.md
└── pyproject.toml
```

## Configuring the weights

Teams disagree about what matters. Defaults:

```
risk = 0.5 * incidents + 0.3 * churn + 0.2 * complexity
```

Override via `--weights incidents=0.6,churn=0.2,complexity=0.2` or a
`.depscore.toml` config file.

## License

MIT
