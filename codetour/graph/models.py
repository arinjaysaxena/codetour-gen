"""Result records of import resolution."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from codetour.parse.models import Reference


class Confidence(StrEnum):
    """How much a resolved link can be trusted. Low-confidence links are never shown as facts."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ResolveStatus(StrEnum):
    RESOLVED = "resolved"  # points at one or more files of this repository
    EXTERNAL = "external"  # standard library or third-party dependency
    UNRESOLVED = "unresolved"  # looks internal (relative, or inside our module) but nothing matched


class ResolvedImport(BaseModel):
    """One import reference together with what it points at."""

    model_config = ConfigDict(frozen=True)

    importer: str
    reference: Reference
    status: ResolveStatus
    confidence: Confidence
    targets: tuple[str, ...] = ()
    symbol: str | None = None  # qualified name inside ``targets[0]`` when a named symbol was bound
    is_module: bool = False  # the import brings a whole module/package into scope, not one name
    note: str | None = None

    @property
    def target(self) -> str | None:
        return self.targets[0] if self.targets else None


def resolved(
    importer: str,
    reference: Reference,
    targets: tuple[str, ...],
    *,
    confidence: Confidence = Confidence.HIGH,
    symbol: str | None = None,
    note: str | None = None,
    module: bool = False,
) -> ResolvedImport:
    return ResolvedImport(
        importer=importer,
        reference=reference,
        status=ResolveStatus.RESOLVED,
        confidence=confidence,
        targets=targets,
        symbol=symbol,
        note=note,
        is_module=module,
    )


def external(importer: str, reference: Reference) -> ResolvedImport:
    return ResolvedImport(
        importer=importer,
        reference=reference,
        status=ResolveStatus.EXTERNAL,
        confidence=Confidence.HIGH,
    )


def unresolved(importer: str, reference: Reference, note: str) -> ResolvedImport:
    return ResolvedImport(
        importer=importer,
        reference=reference,
        status=ResolveStatus.UNRESOLVED,
        confidence=Confidence.LOW,
        note=note,
    )
