"""The tour: ``tour.json`` is the single source of truth for the site and the CodeTour export."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from codetour.entry.models import EntryKind
from codetour.graph.build import EdgeKind
from codetour.graph.models import Confidence

SCHEMA_VERSION: Literal[1] = 1


class Depth(StrEnum):
    QUICK = "quick"
    STANDARD = "standard"
    DEEP = "deep"


class ChapterKind(StrEnum):
    ENTRY = "entry"
    FLOW = "flow"
    DOMAIN = "domain"
    INFRASTRUCTURE = "infrastructure"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class LineSpan(_Frozen):
    """An inclusive range of 1-based source lines."""

    start: int = Field(ge=1)
    end: int = Field(ge=1)

    @property
    def length(self) -> int:
        return self.end - self.start + 1


class Neighbor(_Frozen):
    """A related symbol, with just enough to show a "go deeper" link and to ground narration."""

    id: str
    name: str
    path: str
    line: int = Field(ge=1)
    signature: str


class EntryRef(_Frozen):
    kind: EntryKind
    framework: str
    label: str


class Link(_Frozen):
    """How the previous stop reaches this one in the dependency graph."""

    kind: EdgeKind
    confidence: Confidence


class Narration(_Frozen):
    """Explanation of one stop: 2-4 sentences plus things to watch out for."""

    summary: str
    watch_out: tuple[str, ...] = ()
    source: Literal["model", "template"] = "template"
    removed: tuple[str, ...] = Field(
        default=(), description="identifiers the model invented; their sentences were dropped"
    )


class Stop(_Frozen):
    number: int = Field(ge=1, description="position in the whole tour, used by #/stop/N links")
    symbol_id: str | None = Field(description="None for a stop that points into a file as a whole")
    name: str
    kind: str
    path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    shown: tuple[LineSpan, ...] = Field(description="trimmed lines to display, in order")
    signature: str
    role: str
    entry: EntryRef | None = None
    link_from_previous: Link | None = None
    callers: tuple[Neighbor, ...] = ()
    callees: tuple[Neighbor, ...] = ()
    n_callers: int = Field(default=0, ge=0, description="all callers, of which some are listed")
    n_callees: int = Field(default=0, ge=0)
    score: float = 0.0
    narration: Narration | None = None


class Chapter(_Frozen):
    kind: ChapterKind
    title: str
    summary: Narration | None = None
    stops: tuple[Stop, ...]


class TourStats(_Frozen):
    files: int
    symbols: int
    entry_points: int
    stops: int


class Tour(_Frozen):
    schema_version: Literal[1] = SCHEMA_VERSION
    repo: str
    depth: Depth
    stats: TourStats
    chapters: tuple[Chapter, ...]

    @property
    def stops(self) -> list[Stop]:
        return [s for c in self.chapters for s in c.stops]
