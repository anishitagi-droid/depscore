"""Shared pytest fixtures."""

from __future__ import annotations

import pytest
from click.testing import CliRunner


@pytest.fixture
def runner():
    """A CliRunner with stdout and stderr captured separately.

    This exists because click's default changed incompatibly across
    versions: click <8.2 defaults CliRunner to mix_stderr=True (stdout
    and stderr merged into one stream), and click >=8.2 removed the
    mix_stderr parameter entirely, always keeping the streams separate.

    depscore's own pyproject.toml supports Python 3.9+, but click 8.2+
    dropped 3.9 support -- so a 3.9 install resolves an older click that
    still merges the streams by default. Tests that json.loads()
    result.stdout only pass by accident of which click version happens
    to be installed: on merged streams, the CLI's own progress messages
    (written via click.echo(..., err=True), correctly, from application
    code) leak into stdout ahead of the JSON payload and break parsing.
    This fixture makes every test get separated streams regardless of
    which click version resolved, which is what "read result.stdout as
    just the report" was always supposed to mean.
    """
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:
        # click >=8.2: the parameter was removed because separation is
        # now the only behavior -- nothing further to configure.
        return CliRunner()
