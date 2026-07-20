from __future__ import annotations

from datetime import datetime, timezone

from depscore.git_miner import Commit
from depscore.graph import build_co_change_graph


def _commit(files):
    return Commit(sha="x", author="a", date=datetime.now(timezone.utc), message="m", files=files)


def test_co_changed_files_get_an_edge():
    commits = [_commit(["a.py", "b.py"]), _commit(["a.py", "b.py"]), _commit(["a.py", "c.py"])]
    graph = build_co_change_graph(commits)

    assert graph.neighbors("a.py") == [("b.py", 2), ("c.py", 1)]
    assert graph.neighbors("b.py") == [("a.py", 2)]


def test_single_file_commits_produce_no_edges():
    commits = [_commit(["a.py"]), _commit(["b.py"])]
    graph = build_co_change_graph(commits)
    assert graph.neighbors("a.py") == []


def test_huge_commits_are_excluded_as_noise():
    # A 50-file commit (e.g. a mass reformat) shouldn't link every pair of
    # files as if they meaningfully co-change.
    huge = _commit([f"f{i}.py" for i in range(50)])
    commits = [huge]
    graph = build_co_change_graph(commits, max_files=30)
    assert graph.neighbors("f0.py") == []


def test_neighbors_respects_top_n():
    commits = [_commit(["a.py", "b.py", "c.py", "d.py"])]
    graph = build_co_change_graph(commits)
    assert len(graph.neighbors("a.py", top_n=2)) == 2
