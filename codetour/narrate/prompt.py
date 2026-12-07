"""Grounded prompts: the model only ever sees the code range and graph facts of one stop."""

from __future__ import annotations

from collections.abc import Sequence

from codetour.plan.models import Chapter, Narration, Neighbor, Stop

SYSTEM = (
    "You write one stop of a guided code tour for a developer new to the repository. "
    "Use ONLY the context you are given. Name only identifiers that appear in it; never invent "
    "functions, classes or files. Reply with one JSON object and nothing else: "
    '{"summary": "2-4 sentences: what this code does and why it matters here", '
    '"watch_out": ["up to 3 short notes about surprising or risky details"]}. '
    "Refer to code with `backticks`."
)


def render_code(lines: Sequence[str], stop: Stop) -> str:
    """The shown lines with their numbers, and ``…`` where lines were left out."""
    out: list[str] = []
    last_end: int | None = None
    for span in stop.shown:
        if last_end is not None and span.start > last_end + 1:
            out.append("      …")
        for n in range(span.start, min(span.end, len(lines)) + 1):
            out.append(f"{n:>5}  {lines[n - 1]}")
        last_end = span.end
    return "\n".join(out)


def _neighbors(title: str, items: Sequence[Neighbor], total: int) -> str:
    if not items:
        return f"{title}: none"
    body = "\n".join(f"  - {n.name}: {n.signature.strip()}" for n in items)
    more = f"\n  (and {total - len(items)} more)" if total > len(items) else ""
    return f"{title}:\n{body}{more}"


def build_prompt(
    repo: str,
    chapter: Chapter,
    stop: Stop,
    lines: Sequence[str],
    previous: Narration | None,
) -> str:
    parts = [
        f"Repository: {repo}",
        f"Chapter: {chapter.title}",
        f"Stop {stop.number}: {stop.name} ({stop.kind}) - {stop.role}",
        f"File: {stop.path}, lines {stop.start_line}-{stop.end_line}",
    ]
    if stop.entry is not None:
        parts.append(
            f"Entry point: {stop.entry.kind.value} via {stop.entry.framework}: {stop.entry.label}"
        )
    parts += [
        "Code:",
        render_code(lines, stop),
        _neighbors("Called by (signatures)", stop.callers, stop.n_callers),
        _neighbors("Calls (signatures)", stop.callees, stop.n_callees),
        f"Previous stop summary: {previous.summary if previous else '(this is the first stop)'}",
    ]
    return "\n".join(parts)
