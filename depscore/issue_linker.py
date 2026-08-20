"""Link commits to issues, with an explicit confidence score per link.

See docs/methodology.md for what each confidence tier means and why.
v1 ships direct + label-only linking only. Indirect (PR-based) and
heuristic (timestamp/stack-trace) linking are both intentionally left
out until they can be validated — see docs/methodology.md, section 3.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .git_miner import Commit

_CLOSE_KEYWORDS = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
# Separator between issue numbers in a list: ", ", " and ", ", and ", "&".
_LIST_SEP = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)"
_DIRECT_LIST_PATTERN = re.compile(
    rf"\b{_CLOSE_KEYWORDS}\s+(#\d+(?:{_LIST_SEP}#\d+)*)", re.IGNORECASE
)
_ISSUE_NUM_PATTERN = re.compile(r"#(\d+)")
_BARE_REFERENCE_PATTERN = re.compile(r"#(\d+)\b")

DIRECT_CONFIDENCE = 1.0
LABEL_ONLY_CONFIDENCE = 0.6


@dataclass
class IssueLink:
    commit_sha: str
    issue_number: int
    confidence: float
    link_type: str  # "direct" | "label_only"


def _direct_issue_numbers(message: str) -> list[int]:
    """All issue numbers linked via a close/fix/resolve keyword in a message.

    Handles both a single reference ('fixes #12') and comma/and-separated
    lists ('fixes #12, #13', 'closes #1 and #2') — GitHub's own closing-
    keyword syntax supports both, and real commit messages use both.
    Deduplicated, order-preserving.
    """
    seen: list[int] = []
    for list_match in _DIRECT_LIST_PATTERN.finditer(message):
        for num_match in _ISSUE_NUM_PATTERN.finditer(list_match.group(1)):
            n = int(num_match.group(1))
            if n not in seen:
                seen.append(n)
    return seen


def find_direct_links(commits: list[Commit]) -> list[IssueLink]:
    """Regex-scan commit messages for close/fix/resolve keywords + issue number(s).

    This is the zero-dependency, zero-API-call baseline. It works on any
    git history regardless of whether GitHub access is configured, but it
    undercounts incidents in repos with inconsistent commit conventions —
    depscore reports a linkage-rate warning for this reason (see cli.py).
    """
    links: list[IssueLink] = []
    for commit in commits:
        for issue_number in _direct_issue_numbers(commit.message):
            links.append(
                IssueLink(
                    commit_sha=commit.sha,
                    issue_number=issue_number,
                    confidence=DIRECT_CONFIDENCE,
                    link_type="direct",
                )
            )
    return links


def find_bare_references(commits: list[Commit]) -> dict[str, list[int]]:
    """Commits that mention an issue number without a close/fix keyword.

    These become label_only links if GitHub enrichment confirms the issue
    carries a bug label (see enrich_with_github_labels below). Without
    GitHub access they're returned but unscored.
    """
    refs: dict[str, list[int]] = {}
    for commit in commits:
        direct_nums = set(_direct_issue_numbers(commit.message))
        residual: list[int] = []
        for m in _BARE_REFERENCE_PATTERN.finditer(commit.message):
            n = int(m.group(1))
            if n not in direct_nums and n not in residual:
                residual.append(n)
        if residual:
            refs[commit.sha] = residual
    return refs


def enrich_with_github_labels(
    bare_refs: dict[str, list[int]],
    github_repo: str,
    bug_label: str = "bug",
    token: str | None = None,
) -> list[IssueLink]:
    """Check bare issue references against GitHub's Issues API for a bug label.

    Requires the `requests` package (see `pip install depscore[github]`) and
    a GITHUB_TOKEN (or explicit `token`) with read access to the repo.
    Returns an empty list — never raises — if requests isn't installed or
    no token is available, so this stays a pure enhancement.
    """
    try:
        import requests
    except ImportError:
        return []

    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        return []

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    links: list[IssueLink] = []
    issue_number_cache: dict[int, bool] = {}

    for sha, issue_numbers in bare_refs.items():
        for issue_number in issue_numbers:
            if issue_number not in issue_number_cache:
                url = f"https://api.github.com/repos/{github_repo}/issues/{issue_number}"
                try:
                    resp = requests.get(url, headers=headers, timeout=10)
                    if resp.status_code != 200:
                        issue_number_cache[issue_number] = False
                        continue
                    labels = {lbl["name"].lower() for lbl in resp.json().get("labels", [])}
                    issue_number_cache[issue_number] = bug_label.lower() in labels
                except requests.RequestException:
                    issue_number_cache[issue_number] = False

            if issue_number_cache[issue_number]:
                links.append(
                    IssueLink(
                        commit_sha=sha,
                        issue_number=issue_number,
                        confidence=LABEL_ONLY_CONFIDENCE,
                        link_type="label_only",
                    )
                )
    return links


def linkage_rate(commits: list[Commit], links: list[IssueLink]) -> float:
    """Fraction of commits that produced at least one issue link.

    Used to warn the user when a repo's commit conventions are too
    inconsistent for the incident score to be trustworthy.
    """
    if not commits:
        return 0.0
    linked_shas = {link.commit_sha for link in links}
    return len(linked_shas) / len(commits)
