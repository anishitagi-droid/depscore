from __future__ import annotations

from pathlib import Path

from depscore.ignore import filter_paths, is_ignored, load_patterns


def test_load_patterns_skips_comments_and_blank_lines(tmp_path: Path):
    (tmp_path / ".depscoreignore").write_text(
        "# comment\n\nmigrations/*\n\n*.generated.py\n", encoding="utf-8"
    )
    patterns = load_patterns(tmp_path)
    assert patterns == ["migrations/*", "*.generated.py"]


def test_load_patterns_returns_empty_list_when_file_absent(tmp_path: Path):
    assert load_patterns(tmp_path) == []


def test_is_ignored_matches_nested_directory_pattern():
    patterns = ["migrations/*"]
    assert is_ignored("app/migrations/0001_init.py", patterns)
    assert not is_ignored("app/models.py", patterns)


def test_is_ignored_matches_extension_pattern():
    patterns = ["*.generated.py"]
    assert is_ignored("proto/schema.generated.py", patterns)
    assert not is_ignored("proto/schema.py", patterns)


def test_filter_paths_removes_matching_files(tmp_path: Path):
    (tmp_path / ".depscoreignore").write_text("vendor/*\n", encoding="utf-8")
    paths = ["src/app.py", "vendor/lib.py", "vendor/sub/lib2.py"]
    result = filter_paths(paths, tmp_path)
    assert result == ["src/app.py"]


def test_filter_paths_is_noop_without_ignore_file(tmp_path: Path):
    paths = ["a.py", "b.py"]
    assert filter_paths(paths, tmp_path) == paths
