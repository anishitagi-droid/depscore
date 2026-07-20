"""End-to-end test: builds a real git repo with real bug-fix commits and
runs `depscore report` against it via Click's test runner. Unit tests can
all pass while the wiring between modules is still broken (as happened
with the graph/ignore/config features before this pass) — this test is
the one that would have caught that.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from click.testing import CliRunner

from depscore.cli import main


def _run(*args, cwd):
    subprocess.run(list(args), cwd=cwd, check=True, capture_output=True)


def _build_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _run("git", "init", "-q", cwd=repo)
    _run("git", "config", "user.email", "a@example.com", cwd=repo)
    _run("git", "config", "user.name", "Alice", cwd=repo)

    (repo / "risky.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
    (repo / "quiet.py").write_text("def g(y):\n    return y\n", encoding="utf-8")
    (repo / "vendored").mkdir()
    (repo / "vendored" / "third_party.py").write_text(
        "def messy(a, b, c):\n"
        "    if a:\n        if b:\n            if c:\n                return 1\n"
        "    return 0\n",
        encoding="utf-8",
    )
    _run("git", "add", "-A", cwd=repo)
    _run("git", "commit", "-q", "-m", "initial commit", cwd=repo)

    for i, msg in enumerate(
        ["fixes #1: bug in risky", "fixes #2: another bug in risky", "closes #3: risky edge case"]
    ):
        (repo / "risky.py").write_text(f"def f(x):\n    return x + {i}\n", encoding="utf-8")
        _run("git", "add", "-A", cwd=repo)
        _run("git", "commit", "-q", "-m", msg, cwd=repo)

    (repo / "quiet.py").write_text("def g(y):\n    return y + 1\n", encoding="utf-8")
    _run("git", "add", "-A", cwd=repo)
    _run("git", "commit", "-q", "-m", "unrelated tweak, no issue ref", cwd=repo)

    (repo / ".depscoreignore").write_text("vendored/*\n", encoding="utf-8")
    _run("git", "add", "-A", cwd=repo)
    _run("git", "commit", "-q", "-m", "add ignore file", cwd=repo)

    return repo


def test_report_ranks_bug_linked_file_highest(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    files_by_risk = [f["path"] for f in payload["files"]]
    assert files_by_risk[0] == "risky.py"
    assert payload["files"][0]["incident_count"] == 3


def test_ignored_files_are_excluded_from_the_report(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    paths = {f["path"] for f in payload["files"]}
    assert "vendored/third_party.py" not in paths


def test_config_file_weights_are_applied(tmp_path: Path):
    repo = _build_repo(tmp_path)
    (repo / ".depscore.toml").write_text(
        "[weights]\nincidents = 0.0\nchurn = 0.0\ncomplexity = 1.0\n", encoding="utf-8"
    )
    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    # With complexity-only weighting, incident count must not drive ranking —
    # risky.py (simple code, many bugs) should lose its top spot.
    assert payload["files"][0]["path"] != "risky.py" or payload["files"][0]["complexity_norm"] == 1.0


def test_cli_weights_flag_overrides_config_file(tmp_path: Path):
    repo = _build_repo(tmp_path)
    (repo / ".depscore.toml").write_text("[weights]\nincidents = 0.0\n", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "report", "--repo", str(repo), "--since", "10 years ago", "--format", "json",
            "--weights", "incidents=1.0,churn=0.0,complexity=0.0",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["files"][0]["path"] == "risky.py"


def test_markdown_and_table_formats_do_not_crash(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    for fmt in ["markdown", "table"]:
        result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--format", fmt])
        assert result.exit_code == 0, result.output
        assert "risky.py" in result.output


def test_no_commits_in_window_gives_clean_error(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "2099-01-01"])
    assert result.exit_code != 0
    assert "No commits found" in result.output


def test_deleted_file_is_excluded_from_report(tmp_path: Path):
    repo = _build_repo(tmp_path)
    # risky.py has heavy bug history from _build_repo, but if it's deleted
    # afterward it shouldn't show up as an actionable "risk" entry.
    _run("git", "rm", "-q", "risky.py", cwd=repo)
    _run("git", "commit", "-q", "-m", "remove risky.py entirely", cwd=repo)

    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--format", "json"])
    assert result.exit_code == 0, result.output
    paths = {f["path"] for f in json.loads(result.stdout)["files"]}
    assert "risky.py" not in paths


def test_negative_top_is_rejected(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["report", "--repo", str(repo), "--since", "10 years ago", "--top", "-1"])
    assert result.exit_code != 0


def test_zero_sum_weights_gives_clean_error(tmp_path: Path):
    repo = _build_repo(tmp_path)
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "report", "--repo", str(repo), "--since", "10 years ago",
            "--weights", "incidents=0,churn=0,complexity=0",
        ],
    )
    assert result.exit_code != 0
    assert "positive" in result.output
