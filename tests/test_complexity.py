from __future__ import annotations

from pathlib import Path

from depscore.complexity import score_file


def test_score_file_counts_branches(tmp_path: Path):
    source = """
def branchy(x):
    if x > 0:
        if x > 10:
            return "big"
        return "small"
    elif x < 0:
        return "negative"
    return "zero"
"""
    (tmp_path / "sample.py").write_text(source, encoding="utf-8")
    result = score_file("sample.py", tmp_path)

    assert result.error is None
    assert result.function_count == 1
    # 4 decision points (if x>0, if x>10, elif x<0) => complexity > 1 (base)
    assert result.total_complexity > 1
    assert result.max_function_complexity == result.total_complexity


def test_score_file_handles_syntax_error_without_crashing(tmp_path: Path):
    (tmp_path / "broken.py").write_text("def f(:\n    pass", encoding="utf-8")
    result = score_file("broken.py", tmp_path)
    assert result.error is not None
    assert result.total_complexity == 0


def test_score_file_handles_empty_file(tmp_path: Path):
    (tmp_path / "empty.py").write_text("", encoding="utf-8")
    result = score_file("empty.py", tmp_path)
    assert result.error is None
    assert result.total_complexity == 0
    assert result.function_count == 0


def test_score_file_missing_path_reports_error(tmp_path: Path):
    result = score_file("does_not_exist.py", tmp_path)
    assert result.error is not None
