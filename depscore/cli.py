from __future__ import annotations

from pathlib import Path

import click

from . import __version__
from .complexity import score_files
from .config import load_weights as load_config_weights
from .git_miner import GitMiner
from .graph import build_co_change_graph
from .ignore import filter_paths
from .issue_linker import (
    enrich_with_github_labels,
    find_bare_references,
    find_direct_links,
)
from .issue_linker import linkage_rate as calc_linkage_rate
from .report import RENDERERS
from .scoring import DEFAULT_WEIGHTS, compute_scores


def _parse_weights(raw: str | None) -> dict[str, float] | None:
    """Parse '--weights key=val,...' into a dict, or None if not provided.

    None (rather than DEFAULT_WEIGHTS) so the caller can tell "flag not
    given" apart from "flag explicitly set to defaults" — needed to get
    the --weights > .depscore.toml > built-in precedence right.
    """
    if not raw:
        return None
    weights = dict(DEFAULT_WEIGHTS)
    for part in raw.split(","):
        key, _, value = part.partition("=")
        key = key.strip()
        if key not in weights:
            raise click.BadParameter(
                f"unknown weight key '{key}', expected one of {list(weights)}"
            )
        weights[key] = float(value)
    return weights


@click.group()
@click.version_option(__version__, prog_name="depscore")
def main() -> None:
    """depscore: find the files actually causing your bugs."""


@main.command()
@click.option("--repo", default=".", help="Path to the git repository root.")
@click.option("--since", default="12 months ago", help="How far back to analyze (git-style date expression).")
@click.option("--top", "top_n", default=10, type=click.IntRange(min=1), help="Number of files to include in the report.")
@click.option("--format", "fmt", type=click.Choice(sorted(RENDERERS)), default="table", help="Output format.")
@click.option("--weights", default=None, help="Override weights, e.g. 'incidents=0.6,churn=0.2,complexity=0.2'.")
@click.option("--github-repo", default=None, help="owner/repo — enables label-based issue enrichment.")
@click.option("--bug-label", default="bug", help="Issue label treated as a bug for label-only linking.")
@click.option("--output", type=click.Path(), default=None, help="Write report to a file instead of stdout.")
def report(repo, since, top_n, fmt, weights, github_repo, bug_label, output) -> None:
    """Analyze a repo and print the top-risk-file report."""
    repo_root = Path(repo).resolve()

    try:
        miner = GitMiner(repo_root, since=since)
    except ValueError as exc:
        raise click.ClickException(str(exc))

    try:
        click.echo("Mining git history...", err=True)
        commits = miner.iter_commits()
        if not commits:
            raise click.ClickException(f"No commits found in the window '{since}'.")

        churn = miner.churn_by_file(commits)

        click.echo("Linking commits to issues...", err=True)
        direct_links = find_direct_links(commits)
        all_links = list(direct_links)
        if github_repo:
            bare_refs = find_bare_references(commits)
            enriched = enrich_with_github_labels(bare_refs, github_repo, bug_label=bug_label)
            all_links.extend(enriched)

        lrate = calc_linkage_rate(commits, all_links)

        # Aggregate incident signal per file: a link only tells us the issue
        # number, so we map commit -> files touched -> attribute confidence.
        commit_files = {c.sha: c.files for c in commits}
        incident_raw: dict[str, float] = {}
        incident_counts: dict[str, int] = {}
        for link in all_links:
            for path in commit_files.get(link.commit_sha, []):
                incident_raw[path] = incident_raw.get(path, 0.0) + link.confidence
                incident_counts[path] = incident_counts.get(path, 0) + 1

        click.echo("Scoring complexity (this can take a moment on large repos)...", err=True)
        tracked_py_files = miner.list_tracked_python_files()
    except RuntimeError as exc:
        raise click.ClickException(str(exc))

    py_files = filter_paths(tracked_py_files, repo_root)
    complexity_results = score_files(py_files, repo_root)
    # cast to float: total_complexity is an int (radon's cyclomatic counts
    # are integers), but compute_scores' contract is dict[str, float] --
    # harmless under Python's duck typing today, but the mismatch was
    # silently relying on that rather than being declared, and would have
    # bitten a future refactor that assumed the values really were floats.
    complexity_raw = {
        path: float(fc.total_complexity)
        for path, fc in complexity_results.items()
        if fc.error is None
    }

    # Only report on files that still exist and are still tracked: a file
    # with heavy bug history that was since deleted or renamed isn't
    # something anyone can refactor today, and would otherwise show up as
    # a misleading "risky" entry pointing at a path that no longer exists.
    all_files = sorted((set(churn) | set(complexity_raw) | set(incident_raw)) & set(py_files))
    if not all_files:
        raise click.ClickException("No files found to analyze — check --repo path, that .py files exist, and .depscoreignore isn't excluding everything.")

    churn_raw = {path: fc.recency_weighted_score for path, fc in churn.items()}
    author_counts = {path: fc.author_count for path, fc in churn.items()}

    try:
        cli_weights = _parse_weights(weights)
    except ValueError as exc:
        raise click.ClickException(f"invalid --weights value: {exc}")

    try:
        config_weights = load_config_weights(repo_root)
    except ValueError as exc:
        raise click.ClickException(str(exc))

    # Precedence: --weights flag > .depscore.toml > built-in defaults.
    weight_dict = cli_weights or config_weights or DEFAULT_WEIGHTS

    try:
        scores = compute_scores(
            files=all_files,
            incident_raw=incident_raw,
            incident_counts=incident_counts,
            churn_raw=churn_raw,
            author_counts=author_counts,
            complexity_raw=complexity_raw,
            weights=weight_dict,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc))

    co_change = build_co_change_graph(commits)
    renderer = RENDERERS[fmt]
    rendered = renderer(scores, top_n, linkage_rate=lrate, co_change=co_change)

    if output:
        Path(output).write_text(rendered, encoding="utf-8")
        click.echo(f"Report written to {output}", err=True)
    else:
        click.echo(rendered)


if __name__ == "__main__":
    main()
