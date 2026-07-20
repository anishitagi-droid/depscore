"""A lightweight file graph: nodes are files, edges are co-change relationships.

v1 keeps this in-memory (no graph DB dependency) — it's small enough that a
dict-of-dicts is plenty fast for repos up to tens of thousands of files.
This is deliberately minimal; it exists so `depscore` can answer "what else
tends to change alongside this risky file" as a follow-up query, not as a
general-purpose graph engine.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .git_miner import Commit


@dataclass
class CoChangeGraph:
    # edge[a][b] = number of commits where both a and b changed together
    edges: dict[str, dict[str, int]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(int)))

    def add_commit(self, files: list[str]) -> None:
        unique_files = sorted(set(files))
        for i, a in enumerate(unique_files):
            for b in unique_files[i + 1:]:
                self.edges[a][b] += 1
                self.edges[b][a] += 1

    def neighbors(self, path: str, top_n: int = 5) -> list[tuple[str, int]]:
        """Files most frequently changed alongside `path`, most-frequent first."""
        if path not in self.edges:
            return []
        pairs = sorted(self.edges[path].items(), key=lambda kv: kv[1], reverse=True)
        return pairs[:top_n]


def build_co_change_graph(commits: list[Commit], min_files: int = 2, max_files: int = 30) -> CoChangeGraph:
    """Build the graph, skipping commits that touch too few or suspiciously
    many files (huge commits — e.g. formatting/vendoring — create noisy,
    meaningless co-change edges).
    """
    graph = CoChangeGraph()
    for commit in commits:
        if min_files <= len(commit.files) <= max_files:
            graph.add_commit(commit.files)
    return graph
