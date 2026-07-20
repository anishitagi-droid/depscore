"""Per-file complexity scoring, built on top of radon's cyclomatic complexity."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class FileComplexity:
    path: str
    total_complexity: int = 0
    max_function_complexity: int = 0
    function_count: int = 0
    error: str | None = None


def score_file(path: str, repo_root: Path) -> FileComplexity:
    """Compute cyclomatic complexity for a single Python file via radon.

    radon is an optional-at-runtime import so the rest of depscore can be
    tested/used without it installed, and so a single unparsable file
    doesn't crash the whole run.
    """
    full_path = repo_root / path
    try:
        from radon.complexity import cc_visit
    except ImportError:
        return FileComplexity(path=path, error="radon not installed")

    try:
        source = full_path.read_text(encoding="utf-8", errors="replace")
        blocks = cc_visit(source)
    except SyntaxError as exc:
        return FileComplexity(path=path, error=f"syntax error: {exc}")
    except OSError as exc:
        return FileComplexity(path=path, error=f"read error: {exc}")

    if not blocks:
        return FileComplexity(path=path, total_complexity=0, function_count=0)

    complexities = [b.complexity for b in blocks]
    return FileComplexity(
        path=path,
        total_complexity=sum(complexities),
        max_function_complexity=max(complexities),
        function_count=len(blocks),
    )


def score_files(paths: list[str], repo_root: Path) -> dict[str, FileComplexity]:
    return {path: score_file(path, repo_root) for path in paths}
# bugfix
# bugfix2
