"""Deterministic narration built only from graph facts, used when no model is available."""

from __future__ import annotations

from collections.abc import Sequence

from codetour.entry.models import EntryKind
from codetour.graph.models import Confidence
from codetour.plan.models import Chapter, ChapterKind, Narration, Stop

MANY_CALLERS = 3


def _code(name: str) -> str:
    return f"`{name}`"


def _list(names: Sequence[str]) -> str:
    quoted = [_code(n) for n in names]
    if len(quoted) <= 1:
        return "".join(quoted)
    return ", ".join(quoted[:-1]) + " and " + quoted[-1]


def _opening(stop: Stop, previous: Stop | None) -> str:
    name = _code(stop.name)
    entry = stop.entry
    if entry is not None and stop.symbol_id is None:
        return f"{name} runs code at module level when it is started ({entry.label})."
    if entry is not None:
        return {
            EntryKind.HTTP: f"{name} handles `{entry.label}` ({entry.framework}).",
            EntryKind.PROGRAM: f"Execution starts in {name} ({entry.label}).",
            EntryKind.CLI: f"{name} defines the {entry.framework} command line.",
            EntryKind.UI: f"{name} mounts the {entry.framework} user interface.",
            EntryKind.JOB: f"{name} runs as a {entry.framework} job.",
        }[entry.kind]
    if stop.role.startswith("flow step"):
        step = stop.role.removeprefix("flow step ")
        reached = f", reached from {_code(previous.name)}" if previous else ""
        return f"{name} is step {step} on the main path{reached}."
    if stop.role.startswith("changed"):
        lines = stop.role.removeprefix("changed · ")
        return f"{name} was changed in this diff ({lines}), in `{stop.path}`."
    if stop.role.startswith("impacted"):
        callee = stop.role.removeprefix("impacted · calls ")
        return f"{name} was not changed, but it calls {_code(callee)}, which was."
    if stop.role.startswith("match"):
        words = stop.role.removeprefix("match · ")
        return f"{name} matches your question ({words}); it is a {stop.kind} in `{stop.path}`."
    if stop.role.startswith("related"):
        return f"{name} sits right next to the code your question is about, in `{stop.path}`."
    if stop.role.startswith("infrastructure"):
        return f"{name} is plumbing the rest of the code relies on: a {stop.kind} in `{stop.path}`."
    return f"{name} is one of the most central {stop.kind}s here, defined in `{stop.path}`."


def _connections(stop: Stop) -> list[str]:
    out: list[str] = []
    if stop.n_callers:
        who = _list([n.name for n in stop.callers])
        more = stop.n_callers - len(stop.callers)
        suffix = f" and {more} more" if more > 0 else ""
        plural = "place" if stop.n_callers == 1 else "places"
        out.append(f"It is used from {stop.n_callers} {plural}: {who}{suffix}.")
    elif stop.entry is None:
        out.append("Nothing else in the repository uses it directly.")
    if stop.n_callees:
        more = stop.n_callees - len(stop.callees)
        suffix = f" and {more} more" if more > 0 else ""
        out.append(f"It relies on {_list([n.name for n in stop.callees])}{suffix}.")
    else:
        out.append("It does not depend on other code in this repository.")
    return out


def _watch_out(stop: Stop) -> list[str]:
    notes: list[str] = []
    if stop.n_callers >= MANY_CALLERS:
        notes.append(f"It is used from {stop.n_callers} places, so changing it ripples outwards.")
    shown = sum(s.length for s in stop.shown)
    total = stop.end_line - stop.start_line + 1
    if shown < total:
        notes.append(f"Only the key {shown} of its {total} lines are shown.")
    link = stop.link_from_previous
    if link is not None and link.confidence is not Confidence.HIGH:
        notes.append(
            "The link from the previous stop was matched by name, so check it in the code."
        )
    return notes


def template_narration(stop: Stop, previous: Stop | None = None) -> Narration:
    sentences = [_opening(stop, previous), *_connections(stop)]
    return Narration(
        summary=" ".join(sentences), watch_out=tuple(_watch_out(stop)), source="template"
    )


def chapter_summary(chapter: Chapter) -> Narration:
    names = [s.name for s in chapter.stops]
    listed = _list(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
    if chapter.kind is ChapterKind.ENTRY:
        count = len(names)
        text = (
            f"{count} place{'s' if count != 1 else ''} where execution or requests enter: {listed}."
        )
    elif chapter.kind is ChapterKind.FLOW:
        path = " → ".join(_code(n) for n in names)
        text = f"The heaviest call path from the entry points towards the domain: {path}."
    elif chapter.kind is ChapterKind.DOMAIN:
        text = (
            f"The highest-ranked models and services that the flow touches or leans on: {listed}."
        )
    else:
        text = f"The persistence, clients and configuration the code above relies on: {listed}."
    return Narration(summary=text, source="template")
