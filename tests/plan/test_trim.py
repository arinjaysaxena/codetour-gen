from __future__ import annotations

import itertools

from codetour.plan import LineSpan, merge_spans, trim_definition


def span(a: int, b: int) -> LineSpan:
    return LineSpan(start=a, end=b)


def shown_lines(spans: tuple[LineSpan, ...]) -> list[int]:
    return [n for s in spans for n in range(s.start, s.end + 1)]


def body(n: int) -> list[str]:
    return [f"    step_{i}()" for i in range(1, n + 1)]


class TestMergeSpans:
    def test_joins_overlapping_and_adjacent_spans(self) -> None:
        assert merge_spans([span(5, 7), span(1, 3), span(4, 4)], max_gap=0) == [span(1, 7)]

    def test_keeps_spans_further_apart_than_the_gap(self) -> None:
        assert merge_spans([span(1, 2), span(5, 6)], max_gap=1) == [span(1, 2), span(5, 6)]
        assert merge_spans([span(1, 2), span(4, 6)], max_gap=1) == [span(1, 6)]

    def test_empty(self) -> None:
        assert merge_spans([]) == []


class TestTrimDefinition:
    def test_a_definition_within_the_cap_is_shown_whole(self) -> None:
        lines = ["def f():", *body(5)]
        assert trim_definition(lines, 1, 6, 1, [3], cap=10) == (span(1, 6),)

    def test_a_long_definition_keeps_its_signature_and_key_lines(self) -> None:
        lines = ["def f(a,", "      b):", *body(60)]
        out = trim_definition(lines, 1, 62, 2, [20, 40], cap=8)
        covered = shown_lines(out)
        assert covered[:2] == [1, 2]
        assert 20 in covered
        assert 40 in covered
        assert len(covered) <= 8
        assert 30 not in covered

    def test_returns_and_raises_fill_the_remaining_budget_in_source_order(self) -> None:
        lines = [
            "def f():",
            *body(10),
            "    if bad:",
            "        raise ValueError()",
            *body(10),
            "    return 1",
        ]
        out = trim_definition(lines, 1, len(lines), 1, [], cap=4)
        covered = shown_lines(out)
        assert 13 in covered  # the raise
        assert len(lines) in covered  # the return
        assert len(covered) <= 4

    def test_the_cap_is_never_exceeded_even_with_many_key_lines(self) -> None:
        lines = ["def f():", *body(100)]
        out = trim_definition(lines, 1, 101, 1, list(range(2, 100)), cap=12)
        assert len(shown_lines(out)) <= 12
        assert shown_lines(out)[0] == 1

    def test_a_signature_longer_than_the_cap_is_cut_at_the_cap(self) -> None:
        lines = ["def f(", *["    p,"] * 30, "):", *body(40)]
        out = trim_definition(lines, 1, len(lines), 32, [], cap=6)
        assert shown_lines(out) == [1, 2, 3, 4, 5, 6]

    def test_spans_are_ordered_non_overlapping_and_inside_the_definition(self) -> None:
        lines = ["def f():", *body(80)]
        out = trim_definition(lines, 1, 81, 1, [70, 10, 40, 41, 12], cap=10)
        starts = [s.start for s in out]
        assert starts == sorted(starts)
        for a, b in itertools.pairwise(out):
            assert a.end < b.start
        assert all(1 <= s.start <= s.end <= 81 for s in out)

    def test_one_line_gaps_are_filled_so_excerpts_read_as_code(self) -> None:
        lines = ["def f():", *body(30)]
        out = trim_definition(lines, 1, 31, 1, [4, 6], cap=9)
        assert span(1, 6) == out[0] or shown_lines(out)[:6] == [1, 4, 5, 6] or 5 in shown_lines(out)
        assert 5 in shown_lines(out)

    def test_key_lines_outside_the_body_are_ignored(self) -> None:
        lines = ["def f():", *body(40)]
        out = trim_definition(lines, 1, 41, 1, [900, 0, -3], cap=5)
        assert shown_lines(out) == [1]
