"""Narrate a planned tour: a model when one is configured, graph-fact templates otherwise."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from codetour.graph.build import CodeGraph
from codetour.narrate.cache import NarrationCache
from codetour.narrate.client import ChatClient, ChatError
from codetour.narrate.identifiers import (
    check_sentences,
    split_sentences,
    vocabulary,
)
from codetour.narrate.prompt import SYSTEM, build_prompt
from codetour.narrate.template import chapter_summary, template_narration
from codetour.plan.models import Chapter, Narration, Stop, Tour

MAX_SENTENCES = 4
MAX_NOTES = 3
MAX_TRANSPORT_FAILURES = 2


class ModelNarration(BaseModel):
    """What the model must return for one stop."""

    model_config = ConfigDict(extra="ignore")

    summary: str = Field(min_length=1, max_length=1200)
    watch_out: list[str] = Field(default_factory=list, max_length=6)


@dataclass
class NarrationReport:
    model_stops: int = 0
    #: stops (counted in ``model_stops`` too) whose reply came from the cache instead of the model
    cached_stops: int = 0
    template_stops: int = 0
    flagged: dict[int, tuple[str, ...]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    model_disabled: str | None = None


def parse_reply(text: str) -> ModelNarration:
    """Validate a model reply, tolerating prose or code fences around the JSON object."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("reply contains no JSON object")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"reply is not valid JSON: {error.msg}") from error
    try:
        return ModelNarration.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise ValueError(problems) from error


def ground(reply: ModelNarration, known: frozenset[str]) -> Narration | None:
    """Drop sentences and notes that name identifiers the repository does not define.

    Returns ``None`` when nothing usable is left, so the caller falls back to the template.
    """
    checked = check_sentences(split_sentences(reply.summary), known)
    removed = set(checked.removed)
    notes: list[str] = []
    for note in reply.watch_out:
        verdict = check_sentences([note.strip()], known)
        removed.update(verdict.removed)
        notes.extend(verdict.sentences)
    if not checked.sentences:
        return None
    return Narration(
        summary=" ".join(checked.sentences[:MAX_SENTENCES]),
        watch_out=tuple(notes[:MAX_NOTES]),
        source="model",
        removed=tuple(sorted(removed)),
    )


class _Session:
    def __init__(
        self,
        tour: Tour,
        code: CodeGraph,
        read: Callable[[str], str],
        client: ChatClient | None,
        cache: NarrationCache | None = None,
    ) -> None:
        self.cache = cache
        self.tour = tour
        self.code = code
        self.read = read
        self.client = client
        self.report = NarrationReport()
        self.failures = 0
        self.base_vocabulary = vocabulary(code.table)

    def _ask(self, prompt: str, known: frozenset[str]) -> Narration | None:
        assert self.client is not None
        if self.cache is not None:
            cached = self.cache.get(SYSTEM, prompt)
            if cached is not None:
                try:
                    narration = ground(parse_reply(cached), known)
                except ValueError:
                    narration = None  # an unusable entry is a miss; ask the model again
                else:
                    if narration is not None:
                        self.report.cached_stops += 1
                    return narration
        user = prompt
        for _ in range(2):
            try:
                reply = self.client.complete(SYSTEM, user)
            except ChatError as error:
                self.failures += 1
                self.report.problems.append(str(error))
                if self.failures >= MAX_TRANSPORT_FAILURES:
                    self.report.model_disabled = str(error)
                    self.client = None
                return None
            self.failures = 0
            try:
                parsed = parse_reply(reply)
                if self.cache is not None:
                    self.cache.put(SYSTEM, prompt, reply)
                narration = ground(parsed, known)
            except ValueError as error:
                self.report.problems.append(f"invalid reply: {error}")
                user = f"{prompt}\n\nYour reply was rejected ({error}). Reply with JSON only."
                continue
            if narration is None:
                self.report.problems.append("every sentence named an unknown identifier")
                return None
            return narration
        return None

    def stop(self, chapter: Chapter, stop: Stop, previous: Stop | None) -> Stop:
        narration: Narration | None = None
        if self.client is not None:
            text = self.read(stop.path)
            lines = text.splitlines()
            code_text = "\n".join(lines[stop.start_line - 1 : stop.end_line])
            known = self.base_vocabulary | vocabulary(self.code.table, extra_text=code_text)
            prompt = build_prompt(
                self.tour.repo, chapter, stop, lines, previous.narration if previous else None
            )
            narration = self._ask(prompt, known)
        if narration is None:
            narration = template_narration(stop, previous)
            self.report.template_stops += 1
        else:
            self.report.model_stops += 1
            if narration.removed:
                self.report.flagged[stop.number] = narration.removed
        return stop.model_copy(update={"narration": narration})


def narrate_tour(
    tour: Tour,
    code: CodeGraph,
    read: Callable[[str], str],
    client: ChatClient | None = None,
    cache: NarrationCache | None = None,
) -> tuple[Tour, NarrationReport]:
    """Add narration to every stop and a summary to every chapter."""
    session = _Session(tour, code, read, client, cache)
    chapters: list[Chapter] = []
    previous: Stop | None = None
    for chapter in tour.chapters:
        stops: list[Stop] = []
        for stop in chapter.stops:
            told = session.stop(chapter, stop, previous)
            stops.append(told)
            previous = told
        done = chapter.model_copy(update={"stops": tuple(stops)})
        # A planner that already wrote a summary (question tours) keeps it.
        summary = done.summary if done.summary is not None else chapter_summary(done)
        chapters.append(done.model_copy(update={"summary": summary}))
    return tour.model_copy(update={"chapters": tuple(chapters)}), session.report
