"""Repository scanning: language detection, gitignore-aware walking, parse cache."""

from codetour.scan.cache import ParseCache
from codetour.scan.languages import Language, detect_language
from codetour.scan.walker import (
    ScanLimits,
    ScanResult,
    SkipReason,
    SourceFile,
    scan_repo,
)

__all__ = [
    "Language",
    "ParseCache",
    "ScanLimits",
    "ScanResult",
    "SkipReason",
    "SourceFile",
    "detect_language",
    "scan_repo",
]
