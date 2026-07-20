import pytest

from depscore.scoring import compute_scores, concentration_summary


def test_compute_scores_ranks_high_incident_file_first():
    files = ["a.py", "b.py", "c.py"]
    scores = compute_scores(
        files=files,
        incident_raw={"a.py": 5.0, "b.py": 0.0, "c.py": 1.0},
        incident_counts={"a.py": 5, "b.py": 0, "c.py": 1},
        churn_raw={"a.py": 10, "b.py": 10, "c.py": 10},
        author_counts={"a.py": 3, "b.py": 3, "c.py": 3},
        complexity_raw={"a.py": 20, "b.py": 20, "c.py": 20},
    )
    assert scores[0].path == "a.py"
    assert scores[0].risk > scores[1].risk >= scores[2].risk


def test_compute_scores_handles_flat_dimension_without_crashing():
    # All files tied on every dimension -> risk should be 0, not NaN/crash.
    files = ["a.py", "b.py"]
    scores = compute_scores(
        files=files,
        incident_raw={"a.py": 2.0, "b.py": 2.0},
        incident_counts={"a.py": 2, "b.py": 2},
        churn_raw={"a.py": 5.0, "b.py": 5.0},
        author_counts={"a.py": 1, "b.py": 1},
        complexity_raw={"a.py": 8.0, "b.py": 8.0},
    )
    assert all(s.risk == 0.0 for s in scores)


def test_custom_weights_change_ranking():
    files = ["a.py", "b.py"]
    # a.py: high complexity, no incidents. b.py: high incidents, low complexity.
    common = dict(
        files=files,
        incident_raw={"a.py": 0.0, "b.py": 5.0},
        incident_counts={"a.py": 0, "b.py": 5},
        churn_raw={"a.py": 1.0, "b.py": 1.0},
        author_counts={"a.py": 1, "b.py": 1},
        complexity_raw={"a.py": 50.0, "b.py": 1.0},
    )

    incident_favored = compute_scores(**common, weights={"incidents": 0.9, "churn": 0.05, "complexity": 0.05})
    complexity_favored = compute_scores(**common, weights={"incidents": 0.05, "churn": 0.05, "complexity": 0.9})

    assert incident_favored[0].path == "b.py"
    assert complexity_favored[0].path == "a.py"


def test_concentration_summary_handles_zero_incidents():
    files = ["a.py", "b.py"]
    scores = compute_scores(
        files=files,
        incident_raw={"a.py": 0.0, "b.py": 0.0},
        incident_counts={"a.py": 0, "b.py": 0},
        churn_raw={"a.py": 1.0, "b.py": 2.0},
        author_counts={"a.py": 1, "b.py": 1},
        complexity_raw={"a.py": 5.0, "b.py": 5.0},
    )
    summary = concentration_summary(scores, top_n=1)
    assert "no bug links" in summary.lower()


def test_compute_scores_rejects_missing_weight_key():
    with pytest.raises(ValueError, match="weights must have exactly the keys"):
        compute_scores(
            files=["a.py"],
            incident_raw={}, incident_counts={},
            churn_raw={}, author_counts={},
            complexity_raw={},
            weights={"incidents": 1.0},  # missing churn, complexity
        )


def test_compute_scores_rejects_negative_weight():
    with pytest.raises(ValueError, match="non-negative"):
        compute_scores(
            files=["a.py"],
            incident_raw={}, incident_counts={},
            churn_raw={}, author_counts={},
            complexity_raw={},
            weights={"incidents": -0.5, "churn": 1.0, "complexity": 0.5},
        )


def test_compute_scores_rejects_zero_sum_weights():
    with pytest.raises(ValueError, match="positive"):
        compute_scores(
            files=["a.py"],
            incident_raw={}, incident_counts={},
            churn_raw={}, author_counts={},
            complexity_raw={},
            weights={"incidents": 0.0, "churn": 0.0, "complexity": 0.0},
        )
