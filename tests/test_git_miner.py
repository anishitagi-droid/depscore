"""Integration tests for GitMiner, run against real temporary git repos.

The pure-function tests elsewhere don't touch subprocess/git at all, which
is exactly how the record-separator bug in iter_commits shipped originally:
the parsing logic looked right in isolation but broke on real git log
output. These tests exist to catch that class of bug.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from depscore.git_miner import GitMiner, _parse_git_iso_date


def test_parse_git_iso_date_handles_trailing_z():
    # Regression test: git's %aI (strict ISO, author date) has been
    # observed to render a UTC commit's offset as a trailing "Z" on some
    # git versions/environments (this is exactly what broke CI on
    # Python 3.9/3.10, where fromisoformat() doesn't support "Z" -- that
    # support was only added in 3.11).
    parsed = _parse_git_iso_date("2026-07-22T02:13:24Z")
    assert parsed.year == 2026 and parsed.hour == 2 and parsed.minute == 13


def test_parse_git_iso_date_handles_numeric_offset():
    # The other form git is known to produce for the same semantic
    # offset -- both must parse to the equivalent instant.
    parsed = _parse_git_iso_date("2026-07-22T02:13:24+00:00")
    assert parsed == _parse_git_iso_date("2026-07-22T02:13:24Z")


def test_parse_git_iso_date_handles_non_utc_offset():
    parsed = _parse_git_iso_date("2026-07-20T10:43:21-07:00")
    assert parsed.hour == 10 and parsed.utcoffset().total_seconds() == -7 * 3600


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "a@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Alice"], cwd=path, check=True)


def _commit(path: Path, filename: str, content: str, message: str, author: str | None = None) -> None:
    (path / filename).write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", filename], cwd=path, check=True)
    if author:
        subprocess.run(["git", "config", "user.name", author], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=path, check=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _init_repo(tmp_path)
    return tmp_path


def test_iter_commits_parses_header_and_files_correctly(repo: Path):
    """Regression test: file lists must not bleed into the next commit's header."""
    _commit(repo, "a.py", "print(1)", "first commit")
    _commit(repo, "b.py", "print(2)", "second commit")
    _commit(repo, "a.py", "print(1)\nprint(3)", "third commit, touches a.py again")

    commits = GitMiner(repo, since="10 years ago").iter_commits()

    assert len(commits) == 3
    messages = [c.message for c in commits]
    assert messages == ["third commit, touches a.py again", "second commit", "first commit"]
    # Each commit's file list must contain only its own files, never a
    # fragment of the next header (the exact bug that shipped originally).
    for commit in commits:
        assert all(f.endswith(".py") for f in commit.files)
        assert len(commit.files) == 1


def test_churn_counts_commits_and_authors_per_file(repo: Path):
    _commit(repo, "hot.py", "v1", "commit 1")
    _commit(repo, "hot.py", "v2", "commit 2", author="Bob")
    _commit(repo, "cold.py", "v1", "commit 3", author="Bob")

    miner = GitMiner(repo, since="10 years ago")
    churn = miner.churn_by_file()

    assert churn["hot.py"].commit_count == 2
    assert churn["hot.py"].author_count == 2  # Alice + Bob
    assert churn["cold.py"].commit_count == 1
    assert churn["cold.py"].author_count == 1


def test_since_window_excludes_old_commits(repo: Path):
    _commit(repo, "a.py", "v1", "only commit")
    # git's --since is a LOWER bound (include commits newer than this) — to
    # get zero results we need a cutoff in the future, not in the past.
    miner = GitMiner(repo, since="2099-01-01")
    commits = miner.iter_commits()
    assert commits == []


def test_non_git_directory_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="not a git repository"):
        GitMiner(tmp_path)


def test_corrupted_repo_raises_clean_runtime_error(repo: Path):
    _commit(repo, "a.py", "v1", "init")
    # Corrupt the repo after GitMiner has already validated .git/ exists,
    # so the failure surfaces from the actual git subprocess call.
    (repo / ".git" / "HEAD").write_text("garbage", encoding="utf-8")
    miner = GitMiner(repo, since="10 years ago")
    with pytest.raises(RuntimeError, match="git log"):
        miner.iter_commits()


def test_iter_commits_handles_unicode_filenames(repo: Path):
    # Without -c core.quotePath=false, git renders this as the quoted,
    # octal-escaped string "caf\303\251.py" instead of the real path —
    # which would then never match the same file from `git ls-files`.
    _commit(repo, "café.py", "print(1)", "add unicode file")
    commits = GitMiner(repo, since="10 years ago").iter_commits()
    assert commits[0].files == ["café.py"]


def test_list_tracked_python_files_excludes_non_python(repo: Path):
    _commit(repo, "a.py", "print(1)", "add python file")
    (repo / "notes.txt").write_text("hello", encoding="utf-8")
    subprocess.run(["git", "add", "notes.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "add txt file"], cwd=repo, check=True)

    files = GitMiner(repo, since="10 years ago").list_tracked_python_files()
    assert files == ["a.py"]
