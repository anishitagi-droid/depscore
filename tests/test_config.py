from __future__ import annotations

from pathlib import Path

import pytest

from depscore.config import load_weights


def test_load_weights_returns_none_when_file_absent(tmp_path: Path):
    assert load_weights(tmp_path) is None


def test_load_weights_returns_none_when_no_weights_section(tmp_path: Path):
    (tmp_path / ".depscore.toml").write_text("[other]\nkey = 1\n", encoding="utf-8")
    assert load_weights(tmp_path) is None


def test_load_weights_merges_with_defaults(tmp_path: Path):
    (tmp_path / ".depscore.toml").write_text(
        "[weights]\nincidents = 0.7\n", encoding="utf-8"
    )
    weights = load_weights(tmp_path)
    assert weights["incidents"] == 0.7
    # churn/complexity fall back to defaults since the file only overrode incidents
    assert weights["churn"] == 0.3
    assert weights["complexity"] == 0.2


def test_load_weights_rejects_unknown_key(tmp_path: Path):
    (tmp_path / ".depscore.toml").write_text(
        "[weights]\ntypo_key = 0.5\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unknown weight key"):
        load_weights(tmp_path)


def test_load_weights_rejects_non_numeric_value(tmp_path: Path):
    (tmp_path / ".depscore.toml").write_text(
        '[weights]\nincidents = "high"\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="must be numbers"):
        load_weights(tmp_path)


def test_load_weights_rejects_boolean_value(tmp_path: Path):
    # bool is a subclass of int in Python — without an explicit check,
    # `incidents = true` would silently become weight 1.0.
    (tmp_path / ".depscore.toml").write_text(
        "[weights]\nincidents = true\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="must be numbers"):
        load_weights(tmp_path)
