"""Extract per-file commit history and churn metrics from a git repo."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class Commit:
    sha: str
    author: str
    date: datetime
    message: str
    files: list[str] = field(default_factory=list)


@dataclass
class FileChurn:
    path: str
    commit_count: int = 0
    authors: set[str] = field(default_factory=set)
    recency_weighted_score: float = 0.0
    last_modified: datetime | None = None

    @property
    def author_count(self) -> int:
        return len(self.authors)


def _parse_git_iso_date(iso_date: str) -> datetime:
    """Parse a date string from git's --pretty=format:%aI (strict ISO
    8601, author date).

    datetime.fromisoformat() only gained support for a trailing "Z"
    (Zulu/UTC) suffix in Python 3.11 -- on 3.9/3.10 (both still
    supported per pyproject.toml) it raises ValueError on a "Z"-suffixed
    string. Whether git actually emits "Z" or "+00:00" for a UTC commit
    has been observed to depend on the git version/environment (this
    surfaced as a CI-only failure: it passed locally, where git emitted
    "+00:00", and failed on the GitHub Actions runner, where the same
    placeholder emitted "Z" for the same semantic offset) -- so this
    normalizes "Z" to "+00:00" before parsing rather than assuming
    either form, which is correct on every supported Python version
    regardless of which form git happens to produce.
    """
    if iso_date.endswith("Z"):
        iso_date = iso_date[:-1] + "+00:00"
    return datetime.fromisoformat(iso_date)


class GitMiner:
    """Runs git plumbing commands to extract commit + churn data.

    Deliberately shells out to `git` rather than depending on GitPython —
    fewer dependencies, and git's own CLI output is stable enough to parse.
    """

    _RECORD_SEP = "\x1e"  # record separator between commits
    _FIELD_SEP = "\x1f"   # field separator within a commit header

    def __init__(self, repo_path: str | Path = ".", since: str = "12 months ago"):
        self.repo_path = Path(repo_path).resolve()
        self.since = since
        if not (self.repo_path / ".git").exists():
            raise ValueError(f"{self.repo_path} is not a git repository root")

    def _run(self, args: list[str]) -> str:
        try:
            result = subprocess.run(
                # core.quotePath=false: without this, git octal-escapes and
                # quotes any non-ASCII filename (e.g. "café.py" becomes
                # "caf\303\251.py"), which then can't be matched against the
                # real path from `git ls-files` or the filesystem.
                ["git", "-c", "core.quotePath=false", *args],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=True,
            )
        except FileNotFoundError:
            raise RuntimeError("git executable not found — is git installed and on PATH?")
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"git {' '.join(args)} failed: {exc.stderr.strip()}")
        return result.stdout

    def iter_commits(self) -> list[Commit]:
        """Return all commits since `self.since`, each with its touched files."""
        # The record separator must come *before* each header, not after —
        # git appends the --name-only file list after the formatted line,
        # so a trailing separator would bleed the next commit's header into
        # the previous commit's file list.
        fmt = f"{self._RECORD_SEP}{self._FIELD_SEP.join(['%H', '%an', '%aI', '%s'])}"
        raw = self._run(
            [
                "log",
                f"--since={self.since}",
                f"--pretty=format:{fmt}",
                "--name-only",
            ]
        )

        commits: list[Commit] = []
        for block in raw.split(self._RECORD_SEP):
            block = block.strip("\n")
            if not block.strip():
                continue
            lines = block.split("\n")
            header = lines[0]
            try:
                sha, author, iso_date, message = header.split(self._FIELD_SEP)
            except ValueError:
                raise RuntimeError(
                    f"unexpected git log header format: {header!r} "
                    f"(expected 4 fields separated by a control character)"
                )
            files = [line for line in lines[1:] if line.strip()]
            commits.append(
                Commit(
                    sha=sha,
                    author=author,
                    date=_parse_git_iso_date(iso_date),
                    message=message,
                    files=files,
                )
            )
        return commits

    def churn_by_file(self, commits: list[Commit] | None = None, half_life_days: int = 90) -> dict[str, FileChurn]:
        """Aggregate commits into per-file churn, recency-weighted.

        Recency weighting uses exponential decay so a commit from last week
        counts more than one from 11 months ago, without discarding old
        signal entirely.
        """
        commits = commits if commits is not None else self.iter_commits()
        now = datetime.now(timezone.utc)
        churn: dict[str, FileChurn] = {}

        for commit in commits:
            age_days = max((now - commit.date).total_seconds() / 86400, 0)
            decay_weight = math.exp(-math.log(2) * age_days / half_life_days)

            for path in commit.files:
                fc = churn.setdefault(path, FileChurn(path=path))
                fc.commit_count += 1
                fc.authors.add(commit.author)
                fc.recency_weighted_score += decay_weight
                if fc.last_modified is None or commit.date > fc.last_modified:
                    fc.last_modified = commit.date

        return churn

    def list_tracked_python_files(self) -> list[str]:
        raw = self._run(["ls-files", "*.py"])
        return [line for line in raw.splitlines() if line.strip()]
