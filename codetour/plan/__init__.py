"""Tour planning: chapters, stop selection, ordering and code-range trimming."""

from codetour.plan.models import (
    SCHEMA_VERSION,
    Chapter,
    ChapterKind,
    Depth,
    EntryRef,
    LineSpan,
    Link,
    Narration,
    Neighbor,
    Stop,
    Tour,
    TourStats,
)
from codetour.plan.planner import BUDGETS, Budget, is_infrastructure, plan_tour
from codetour.plan.trim import merge_spans, trim_definition

__all__ = [
    "BUDGETS",
    "SCHEMA_VERSION",
    "Budget",
    "Chapter",
    "ChapterKind",
    "Depth",
    "EntryRef",
    "LineSpan",
    "Link",
    "Narration",
    "Neighbor",
    "Stop",
    "Tour",
    "TourStats",
    "is_infrastructure",
    "merge_spans",
    "plan_tour",
    "trim_definition",
]
