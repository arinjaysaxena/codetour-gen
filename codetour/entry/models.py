"""Records produced by entry-point detection."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EntryKind(StrEnum):
    PROGRAM = "program"
    CLI = "cli"
    HTTP = "http"
    UI = "ui"
    JOB = "job"


class EntryPoint(BaseModel):
    """A place where execution or a request enters the code base."""

    model_config = ConfigDict(frozen=True)

    kind: EntryKind
    framework: str
    path: str
    line: int = Field(ge=1)
    label: str
    symbol: str | None = Field(default=None, description="qualified name of the handler, if any")
    detector: str
