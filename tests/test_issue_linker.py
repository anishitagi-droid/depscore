from datetime import datetime, timezone
from unittest.mock import patch

from depscore.git_miner import Commit
from depscore.issue_linker import (
    enrich_with_github_labels,
    find_bare_references,
    find_direct_links,
    linkage_rate,
)


def _commit(sha, message, files=None):
    return Commit(sha=sha, author="dev", date=datetime.now(timezone.utc), message=message, files=files or ["x.py"])


def test_find_direct_links_matches_common_keywords():
    commits = [
        _commit("1", "fixes #12: null pointer in parser"),
        _commit("2", "Closes #45"),
        _commit("3", "resolved #7 (typo)"),
        _commit("4", "unrelated commit, no issue ref"),
    ]
    links = find_direct_links(commits)
    numbers = sorted(l.issue_number for l in links)
    assert numbers == [7, 12, 45]
    assert all(l.confidence == 1.0 for l in links)


def test_bare_references_excludes_direct_links():
    commits = [_commit("1", "see #99 for context, fixes #100")]
    refs = find_bare_references(commits)
    assert refs["1"] == [99]


def test_find_direct_links_handles_comma_separated_list():
    commits = [_commit("1", "fixes #12, #13, and #14")]
    links = find_direct_links(commits)
    numbers = sorted(l.issue_number for l in links)
    assert numbers == [12, 13, 14]
    assert all(l.commit_sha == "1" and l.confidence == 1.0 for l in links)


def test_find_direct_links_handles_and_separator_without_comma():
    commits = [_commit("1", "closes #1 and #2")]
    links = find_direct_links(commits)
    assert sorted(l.issue_number for l in links) == [1, 2]


def test_find_direct_links_does_not_pull_in_unrelated_trailing_number():
    # The second #13 is not part of the list — it's a separate, unrelated
    # reference later in the message and must not be swept in.
    commits = [_commit("1", "fixes #12, some unrelated note about #13")]
    links = find_direct_links(commits)
    assert [l.issue_number for l in links] == [12]


def test_find_direct_links_deduplicates_repeated_number():
    commits = [_commit("1", "fixes #12, also fixes #12 again in this same commit")]
    links = find_direct_links(commits)
    assert len(links) == 1


def test_bare_references_excludes_all_numbers_from_a_direct_list():
    commits = [_commit("1", "fixes #12, #13 — also see #14 for background")]
    refs = find_bare_references(commits)
    assert refs["1"] == [14]


def test_linkage_rate():
    commits = [_commit("1", "fixes #1"), _commit("2", "no ref here")]
    links = find_direct_links(commits)
    rate = linkage_rate(commits, links)
    assert rate == 0.5


def test_enrich_returns_empty_without_token():
    # No GITHUB_TOKEN in env and no explicit token -> must not attempt a
    # network call at all, just return [].
    with patch.dict("os.environ", {}, clear=True):
        links = enrich_with_github_labels({"1": [42]}, "owner/repo")
    assert links == []


class _FakeResponse:
    def __init__(self, status_code, labels):
        self.status_code = status_code
        self._labels = labels

    def json(self):
        return {"labels": [{"name": name} for name in self._labels]}


def test_enrich_links_issue_with_matching_bug_label():
    fake_response = _FakeResponse(200, ["bug", "priority-high"])
    with patch("requests.get", return_value=fake_response) as mock_get:
        links = enrich_with_github_labels({"abc": [42]}, "owner/repo", token="fake-token")

    assert len(links) == 1
    assert links[0].issue_number == 42
    assert links[0].link_type == "label_only"
    assert links[0].confidence == 0.6
    mock_get.assert_called_once()
    assert "42" in mock_get.call_args[0][0]


def test_enrich_skips_issue_without_bug_label():
    fake_response = _FakeResponse(200, ["enhancement"])
    with patch("requests.get", return_value=fake_response):
        links = enrich_with_github_labels({"abc": [42]}, "owner/repo", token="fake-token")
    assert links == []


def test_enrich_skips_issue_on_404():
    fake_response = _FakeResponse(404, [])
    with patch("requests.get", return_value=fake_response):
        links = enrich_with_github_labels({"abc": [999]}, "owner/repo", token="fake-token")
    assert links == []


def test_enrich_caches_repeated_issue_lookups():
    fake_response = _FakeResponse(200, ["bug"])
    with patch("requests.get", return_value=fake_response) as mock_get:
        links = enrich_with_github_labels(
            {"commit_a": [42], "commit_b": [42]}, "owner/repo", token="fake-token"
        )
    assert len(links) == 2  # both commits linked
    mock_get.assert_called_once()  # but only one API call for the shared issue number
