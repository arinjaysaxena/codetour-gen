"""Trim a definition to its signature plus the lines that matter, within a line cap."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from codetour.plan.models import LineSpan

_FLOW_WORDS = re.compile(r"^\s*(return|raise|throw|yield)\b")


def merge_spans(spans: Iterable[LineSpan], max_gap: int = 1) -> list[LineSpan]:
    """Sort spans and join the ones that overlap or are separated by at most ``max_gap`` lines."""
    merged: list[LineSpan] = []
    for span in sorted(spans, key=lambda s: (s.start, s.end)):
        if merged and span.start <= merged[-1].end + 1 + max_gap:
            last = merged[-1]
            merged[-1] = LineSpan(start=last.start, end=max(last.end, span.end))
        else:
            merged.append(span)
    return merged


def trim_definition(
    lines: Sequence[str],
    start: int,
    end: int,
    signature_lines: int,
    key_lines: Iterable[int],
    cap: int,
) -> tuple[LineSpan, ...]:
    """Choose at most ``cap`` lines of ``start..end`` to show.

    A definition that fits is shown whole. Otherwise the signature always stays, then key lines
    are added in priority order (graph edges first, given by the caller, then returns and raises
    in source order) until the cap is reached. Neighbouring lines are joined so the viewer shows
    few, readable excerpts rather than scattered single lines.
    """
    end = min(end, len(lines)) if lines else end
    if end - start + 1 <= cap:
        return (LineSpan(start=start, end=end),)
    sig_end = min(start + max(signature_lines, 1) - 1, end)
    chosen: set[int] = set(range(start, min(sig_end, start + cap - 1) + 1))
    flow = [n for n in range(sig_end + 1, end + 1) if _FLOW_WORDS.match(lines[n - 1])]
    ordered = [n for n in key_lines if sig_end < n <= end] + flow
    for n in ordered:
        if n in chosen:
            continue
        if len(chosen) >= cap:
            break
        chosen.add(n)
    runs: list[LineSpan] = []
    for n in sorted(chosen):
        if runs and n == runs[-1].end + 1:
            runs[-1] = LineSpan(start=runs[-1].start, end=n)
        else:
            runs.append(LineSpan(start=n, end=n))
    # Fill one-line gaps while staying under the cap, so excerpts read as code, not confetti.
    budget = cap - len(chosen)
    out: list[LineSpan] = []
    for span in runs:
        if out and span.start - out[-1].end == 2 and budget > 0:
            out[-1] = LineSpan(start=out[-1].start, end=span.end)
            budget -= 1
        else:
            out.append(span)
    return tuple(out)
