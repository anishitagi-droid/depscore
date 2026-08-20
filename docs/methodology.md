# Methodology

This document exists because a tool like this can easily overclaim
precision it doesn't have. Read this before trusting the numbers.

## 1. Complexity score

Computed per-file by summing cyclomatic complexity across all functions
and methods in the file (via `radon`). This is a well-understood, boring
metric — we don't reinvent it, just consume and normalize it.

Caveats:
- Large files with many small, simple functions can score similarly to
  small files with one gnarly function. `depscore` also reports max
  single-function complexity alongside the file total for this reason.
- Generated code and vendored files should be excluded via
  `.depscoreignore` (same syntax as `.gitignore`) or scores will be
  meaningless noise.

## 2. Churn score

Derived from `git log` over the configured window (`--since`, default
12 months):

- commit count touching the file
- distinct author count
- recency-weighted activity (a commit last week counts more than one
  11 months ago — exponential decay, half-life 90 days)

Churn is a proxy for "actively contested code," not risk by itself.
A file with high churn and zero incidents is probably just under active
development, not dangerous.

## 3. Incident score — the part to be skeptical of

We attempt to link bug-fix commits back to the files they touched, then
back to the issue that motivated them. Every link carries a **confidence
score** rather than being treated as certain:

| Link type | Signal | Confidence | Shipped in v1? |
|---|---|---|---|
| Direct | Commit message contains `fixes #N` / `closes #N` / `resolves #N` | 1.0 | Yes |
| Label-only | Issue #N referenced (not closed) and issue has a `bug` label | 0.6 | Yes |
| Indirect | Commit is part of a PR that GitHub recorded as closing issue #N | 0.8 | **No — planned v2** |
| Heuristic | Commit lands within N days of issue filing and touches a file/function named in the issue body or stack trace | 0.3–0.5 | **No — planned v2** |

A file's incident score is the confidence-weighted sum of bug-linked
commits touching it, not a raw count. This means:

- A repo with inconsistent commit message discipline (no `fixes #N`
  conventions) will under-report incidents. `depscore report` prints a
  linkage-rate warning if fewer than 30% of closed bug issues could be
  linked to any commit, so you know to distrust the incident dimension
  for that repo.
- Reverted or re-opened issues are not currently down-weighted. This is
  a known gap.
- We do not attempt sentiment or root-cause analysis on issue bodies.
  "Bug" is defined purely by the `bug` label (configurable via
  `--bug-label`) — repos without consistent labeling will get weaker
  signal here too.

## 4. Composite risk score

```
risk = w_incident * normalize(incident_score)
     + w_churn    * normalize(churn_score)
     + w_complex  * normalize(complexity_score)
```

Normalization is min-max scaled within the analyzed file set, not
against any external benchmark — risk scores are only meaningful
*relative to other files in the same run*, not comparable across repos
or across separate runs with different `--since` windows.

Default weights (`0.5 / 0.3 / 0.2`) favor incident history because
that's the hardest-to-fake, most outcome-grounded signal. Override if
your repo's issue tracking is too sparse to trust — see README.

## What this tool is not

- Not a bug predictor. It describes historical risk concentration, not
  future defect probability.
- Not a substitute for code review or testing.
- Not language-agnostic yet (Python only in v1).
- Not able to reason about *why* a file is risky beyond the three
  signals above — that's a judgment call for the reader.
