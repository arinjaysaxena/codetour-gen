"""Tour planning: chapters, stop selection, ordering and code-range trimming."""

from codetour.plan.diff import DiffSummary, NoChangesError, plan_diff_tour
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
from codetour.plan.planner import BUDGETS, Budget, Planner, is_infrastructure, plan_tour
from codetour.plan.quality import (
    DEFAULT_TOLERANCE,
    DEFAULT_TOP,
    TourQuality,
    format_quality,
    gate_failures,
    measure_tour,
    quality_annotation,
    quality_junit,
    quality_markdown,
)
from codetour.plan.question import QuestionError, plan_question_tour, question_terms
from codetour.plan.trim import merge_spans, trim_definition

__all__ = [
    "BUDGETS",
    "DEFAULT_TOLERANCE",
    "DEFAULT_TOP",
    "SCHEMA_VERSION",
    "Budget",
    "Chapter",
    "ChapterKind",
    "Depth",
    "DiffSummary",
    "EntryRef",
    "LineSpan",
    "Link",
    "Narration",
    "Neighbor",
    "NoChangesError",
    "Planner",
    "QuestionError",
    "Stop",
    "Tour",
    "TourQuality",
    "TourStats",
    "format_quality",
    "gate_failures",
    "is_infrastructure",
    "measure_tour",
    "merge_spans",
    "plan_diff_tour",
    "plan_question_tour",
    "plan_tour",
    "quality_annotation",
    "quality_junit",
    "quality_markdown",
    "question_terms",
    "trim_definition",
]
