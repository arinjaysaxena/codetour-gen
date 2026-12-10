"""Export a tour as one Markdown document: readable in a pull request, wiki or plain editor."""

from __future__ import annotations

from pathlib import Path

from codetour.export.bundle import collect_sources
from codetour.plan import Chapter, Narration, Stop, Tour
from codetour.scan.languages import detect_language

TOUR_FILENAME = "TOUR.md"


def _fence_for(code: str) -> str:
    """A backtick fence longer than any run of backticks inside ``code``."""
    longest = run = 0
    for char in code:
        run = run + 1 if char == "`" else 0
        longest = max(longest, run)
    return "`" * max(3, longest + 1)


def _narration(narration: Narration | None) -> list[str]:
    if narration is None:
        return []
    lines = [narration.summary.strip()]
    if narration.watch_out:
        lines += ["", "**Watch out for**", ""]
        lines += [f"- {item}" for item in narration.watch_out]
    return lines


def _excerpt(stop: Stop, source: str | None) -> list[str]:
    if source is None:
        return ["_Source not available for this file._"]
    lines = source.splitlines()
    language = detect_language(stop.path)
    pieces: list[str] = []
    for index, span in enumerate(stop.shown):
        chunk = lines[span.start - 1 : span.end]
        if index > 0 and span.start > stop.shown[index - 1].end + 1:
            pieces.append("…")
        pieces.extend(chunk)
    code = "\n".join(pieces)
    fence = _fence_for(code)
    return [f"{fence}{language.value if language else ''}", code, fence]


def _stop(stop: Stop, source: str | None) -> list[str]:
    out = [f"### {stop.number}. `{stop.name}`", ""]
    out.append(f"`{stop.path}:{stop.start_line}-{stop.end_line}`")
    if stop.role:
        out += ["", f"_{stop.role}_"]
    body = _narration(stop.narration)
    if body:
        out += ["", *body]
    out += ["", *_excerpt(stop, source)]
    if stop.callees:
        out += ["", "**Calls:** " + ", ".join(f"`{n.name}`" for n in stop.callees)]
    if stop.callers:
        out += ["", "**Called by:** " + ", ".join(f"`{n.name}`" for n in stop.callers)]
    return out


def _contents(tour: Tour) -> list[str]:
    lines = ["## Contents", ""]
    for number, chapter in enumerate(tour.chapters, start=1):
        names = ", ".join(f"`{s.name}`" for s in chapter.stops)
        lines.append(f"{number}. **{chapter.title}**: {names}")
    return lines


def _chapter(chapter: Chapter, number: int, sources: dict[str, str]) -> list[str]:
    out = [f"## {number}. {chapter.title}", ""]
    summary = _narration(chapter.summary)
    if summary:
        out += [*summary, ""]
    for stop in chapter.stops:
        out += [*_stop(stop, sources.get(stop.path)), ""]
    return out


def tour_to_markdown(tour: Tour, root: Path) -> str:
    """Render the tour as Markdown, reading each stop's code from the repository at ``root``."""
    sources = collect_sources(tour, root).sources
    out = [
        f"# {tour.repo}: a guided tour",
        "",
        f"{tour.stats.stops} stops in {len(tour.chapters)} chapters across "
        f"{tour.stats.files} files and {tour.stats.symbols} symbols.",
        "",
        *_contents(tour),
        "",
    ]
    for number, chapter in enumerate(tour.chapters, start=1):
        out += _chapter(chapter, number, sources)
    return "\n".join(out).rstrip("\n") + "\n"


def write_markdown(tour: Tour, root: Path, target: Path) -> Path:
    """Write the Markdown tour to ``target`` (a file path) and return it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tour_to_markdown(tour, root), encoding="utf-8")
    return target
