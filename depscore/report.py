"""Render scored files as a CLI table, markdown, or JSON."""

from __future__ import annotations

import io
import json

from .graph import CoChangeGraph
from .scoring import FileScore, concentration_summary


def _top_neighbor(path: str, co_change: CoChangeGraph | None) -> str:
    """One-line 'also changes with X (4x)' string, or '' if no co-change data.

    Surfaced so a risky file's report entry hints at *what else* to look at
    during a refactor — a file rarely breaks in isolation.
    """
    if co_change is None:
        return ""
    neighbors = co_change.neighbors(path, top_n=1)
    if not neighbors:
        return ""
    other_path, count = neighbors[0]
    return f"{other_path} ({count}x)"


def to_table(
    scores: list[FileScore],
    top_n: int,
    linkage_rate: float | None = None,
    co_change: CoChangeGraph | None = None,
) -> str:
    from rich.console import Console
    from rich.table import Table

    top = scores[:top_n]
    table = Table(title=f"Top {len(top)} risk files")
    table.add_column("#", justify="right")
    table.add_column("File")
    table.add_column("Risk", justify="right")
    table.add_column("Bugs", justify="right")
    table.add_column("Churn", justify="right")
    table.add_column("Cx", justify="right")
    table.add_column("Authors", justify="right")
    if co_change is not None:
        table.add_column("Often changes with")

    for i, s in enumerate(top, start=1):
        row = [
            str(i),
            s.path,
            f"{s.risk:.1f}",
            str(s.incident_count),
            f"{s.churn_raw:.0f}",
            f"{s.complexity_raw:.0f}",
            str(s.author_count),
        ]
        if co_change is not None:
            row.append(_top_neighbor(s.path, co_change))
        table.add_row(*row)

    buf = io.StringIO()
    console = Console(file=buf, width=110)
    console.print(table)
    console.print(concentration_summary(scores, top_n))
    if linkage_rate is not None and linkage_rate < 0.3:
        console.print(
            f"\n[yellow]Warning:[/yellow] only {linkage_rate*100:.0f}% of commits "
            f"could be linked to an issue. Incident scores may be unreliable for "
            f"this repo — see docs/methodology.md."
        )
    return buf.getvalue()


def to_markdown(
    scores: list[FileScore],
    top_n: int,
    linkage_rate: float | None = None,
    co_change: CoChangeGraph | None = None,
) -> str:
    top = scores[:top_n]
    header = "| # | File | Risk | Bugs | Churn | Complexity | Authors |"
    sep = "|---|---|---|---|---|---|---|"
    if co_change is not None:
        header += " Often changes with |"
        sep += "---|"
    lines = [header, sep]
    for i, s in enumerate(top, start=1):
        line = (
            f"| {i} | `{s.path}` | {s.risk:.1f} | {s.incident_count} | "
            f"{s.churn_raw:.0f} | {s.complexity_raw:.0f} | {s.author_count} |"
        )
        if co_change is not None:
            line += f" {_top_neighbor(s.path, co_change)} |"
        lines.append(line)
    lines.append("")
    lines.append(concentration_summary(scores, top_n))
    if linkage_rate is not None and linkage_rate < 0.3:
        lines.append("")
        lines.append(
            f"> **Warning:** only {linkage_rate*100:.0f}% of commits could be "
            f"linked to an issue. Incident scores may be unreliable for this "
            f"repo — see `docs/methodology.md`."
        )
    return "\n".join(lines)


def to_json(
    scores: list[FileScore],
    top_n: int,
    linkage_rate: float | None = None,
    co_change: CoChangeGraph | None = None,
) -> str:
    top = scores[:top_n]
    payload = {
        "linkage_rate": linkage_rate,
        "summary": concentration_summary(scores, top_n),
        "files": [
            {
                "path": s.path,
                "risk": round(s.risk, 3),
                "incident_count": s.incident_count,
                "churn_raw": round(s.churn_raw, 3),
                "complexity_raw": round(s.complexity_raw, 3),
                "author_count": s.author_count,
                "incident_norm": round(s.incident_norm, 3),
                "churn_norm": round(s.churn_norm, 3),
                "complexity_norm": round(s.complexity_norm, 3),
                "co_change_neighbors": (
                    [{"path": p, "count": c} for p, c in co_change.neighbors(s.path, top_n=3)]
                    if co_change is not None
                    else None
                ),
            }
            for s in top
        ],
    }
    return json.dumps(payload, indent=2)


RENDERERS = {"table": to_table, "markdown": to_markdown, "json": to_json}
