"""Normalize the three signal dimensions and combine into a composite risk score.

Normalization is min-max scaled *within the analyzed file set* — see
docs/methodology.md section 4 for why scores aren't comparable across runs
or repos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_WEIGHTS = {"incidents": 0.5, "churn": 0.3, "complexity": 0.2}


@dataclass
class FileScore:
    path: str
    incident_raw: float = 0.0
    churn_raw: float = 0.0
    complexity_raw: float = 0.0
    incident_count: int = 0  # unweighted count, for human-readable display
    author_count: int = 0
    incident_norm: float = 0.0
    churn_norm: float = 0.0
    complexity_norm: float = 0.0
    risk: float = 0.0
    notes: list[str] = field(default_factory=list)


def _min_max_normalize(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    lo = min(values.values())
    hi = max(values.values())
    if hi == lo:
        # All files tied on this dimension — treat as zero signal rather
        # than an arbitrary constant, so a flat metric doesn't skew risk.
        return {k: 0.0 for k in values}
    return {k: (v - lo) / (hi - lo) for k, v in values.items()}


def compute_scores(
    files: list[str],
    incident_raw: dict[str, float],
    incident_counts: dict[str, int],
    churn_raw: dict[str, float],
    author_counts: dict[str, int],
    complexity_raw: dict[str, float],
    weights: dict[str, float] | None = None,
) -> list[FileScore]:
    weights = weights or DEFAULT_WEIGHTS
    if set(weights) != set(DEFAULT_WEIGHTS):
        raise ValueError(
            f"weights must have exactly the keys {sorted(DEFAULT_WEIGHTS)}, got {sorted(weights)}"
        )
    if any(w < 0 for w in weights.values()):
        raise ValueError("weights must be non-negative")
    total_weight = sum(weights.values())
    if total_weight <= 0:
        raise ValueError("weights must sum to a positive number")
    norm_weights = {k: v / total_weight for k, v in weights.items()}

    inc_norm = _min_max_normalize({f: incident_raw.get(f, 0.0) for f in files})
    churn_norm = _min_max_normalize({f: churn_raw.get(f, 0.0) for f in files})
    complexity_norm = _min_max_normalize({f: complexity_raw.get(f, 0.0) for f in files})

    scores: list[FileScore] = []
    for f in files:
        fs = FileScore(
            path=f,
            incident_raw=incident_raw.get(f, 0.0),
            churn_raw=churn_raw.get(f, 0.0),
            complexity_raw=complexity_raw.get(f, 0.0),
            incident_count=incident_counts.get(f, 0),
            author_count=author_counts.get(f, 0),
            incident_norm=inc_norm.get(f, 0.0),
            churn_norm=churn_norm.get(f, 0.0),
            complexity_norm=complexity_norm.get(f, 0.0),
        )
        fs.risk = (
            norm_weights["incidents"] * fs.incident_norm
            + norm_weights["churn"] * fs.churn_norm
            + norm_weights["complexity"] * fs.complexity_norm
        ) * 10  # scale to a friendlier 0-10 range
        scores.append(fs)

    scores.sort(key=lambda s: s.risk, reverse=True)
    return scores


def concentration_summary(scores: list[FileScore], top_n: int) -> str:
    """'These N files (X% of codebase) account for Y% of bug-linked commits.'"""
    if not scores:
        return "No files analyzed."
    total_files = len(scores)
    total_incidents = sum(s.incident_count for s in scores)
    top = scores[:top_n]
    top_incidents = sum(s.incident_count for s in top)

    file_pct = (len(top) / total_files) * 100
    if total_incidents == 0:
        return (
            f"These {len(top)} files ({file_pct:.0f}% of the codebase) are the "
            f"highest-risk by churn/complexity — no bug links were found in "
            f"this window, so incident concentration can't be computed."
        )
    incident_pct = (top_incidents / total_incidents) * 100
    return (
        f"These {len(top)} files ({file_pct:.0f}% of the codebase) account "
        f"for {incident_pct:.0f}% of bug-linked commits in this window."
    )
