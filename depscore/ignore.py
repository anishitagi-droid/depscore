"""Filter out generated/vendored files via a `.depscoreignore` file.

Without this, generated code (migrations, protobuf output, vendored
dependencies checked into the repo) pollutes every score: it inflates
complexity totals, dilutes churn signal, and never lines up with real
incidents. `docs/methodology.md` already told users to rely on this —
this module is what actually makes that true.

Pattern syntax is intentionally a subset of .gitignore: one fnmatch-style
glob per line, '#' starts a comment, blank lines are skipped. Full
.gitignore semantics (negation, directory-only patterns, anchoring) are
not supported — that complexity isn't earned until someone hits its
limits in practice.
"""

from __future__ import annotations

import fnmatch
from pathlib import Path

IGNORE_FILENAME = ".depscoreignore"


def load_patterns(repo_root: Path) -> list[str]:
    ignore_file = repo_root / IGNORE_FILENAME
    if not ignore_file.exists():
        return []
    patterns = []
    for line in ignore_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(line)
    return patterns


def is_ignored(path: str, patterns: list[str]) -> bool:
    """Match a pattern against the full path and every path suffix, so a
    pattern like `migrations/*` matches `app/migrations/0001_init.py` the
    way a .gitignore user would expect, not just a pattern anchored at the
    repo root.
    """
    if not patterns:
        return False
    parts = Path(path).parts
    suffixes = ["/".join(parts[i:]) for i in range(len(parts))]
    return any(fnmatch.fnmatch(suffix, pattern) for suffix in suffixes for pattern in patterns)


def filter_paths(paths: list[str], repo_root: Path) -> list[str]:
    patterns = load_patterns(repo_root)
    if not patterns:
        return paths
    return [p for p in paths if not is_ignored(p, patterns)]
