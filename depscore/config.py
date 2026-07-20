"""Load risk-weight overrides from `.depscore.toml`.

README promises `.depscore.toml` as an alternative to the `--weights` CLI
flag for teams that want the config checked into the repo instead of
retyped on every run. This is what makes that true.

Precedence (highest wins): --weights flag > .depscore.toml > built-in
defaults. That ordering lives in cli.py, not here — this module only
knows how to read the file.
"""

from __future__ import annotations

from pathlib import Path

from .scoring import DEFAULT_WEIGHTS

CONFIG_FILENAME = ".depscore.toml"


def _load_toml(path: Path) -> dict:
    try:
        import tomllib  # Python 3.11+
    except ImportError:
        import tomli as tomllib  # Python 3.9-3.10, via the tomli backport
    with path.open("rb") as f:
        return tomllib.load(f)


def load_weights(repo_root: Path) -> dict[str, float] | None:
    """Return weight overrides from .depscore.toml, or None if absent.

    Returning None (rather than defaults) lets the caller distinguish
    "no config file" from "config file explicitly sets defaults" — useful
    for the linkage-rate-style transparency this tool tries to maintain
    about where its numbers come from.
    """
    config_path = repo_root / CONFIG_FILENAME
    if not config_path.exists():
        return None

    data = _load_toml(config_path)
    weights_section = data.get("weights", {})
    if not weights_section:
        return None

    unknown = set(weights_section) - set(DEFAULT_WEIGHTS)
    if unknown:
        raise ValueError(
            f"{CONFIG_FILENAME} has unknown weight key(s) {sorted(unknown)}; "
            f"expected a subset of {sorted(DEFAULT_WEIGHTS)}"
        )

    non_numeric = {k: v for k, v in weights_section.items() if isinstance(v, bool) or not isinstance(v, (int, float))}
    if non_numeric:
        raise ValueError(
            f"{CONFIG_FILENAME} weight value(s) must be numbers, got "
            f"{ {k: type(v).__name__ for k, v in non_numeric.items()} }"
        )

    merged = dict(DEFAULT_WEIGHTS)
    merged.update(weights_section)
    return merged
