"""Unit tests for the mutation-kill attribution helpers.

Each test hands the helper a mapping it owns and asserts the reported node ids,
so the reports are pinned by kill-set membership rather than by position or size.
"""

from mutation_kills import subsumed_tests, zero_kill_tests
import pytest


@pytest.mark.parametrize(
    ("kills_by_test", "expected"),
    [
        ({"a": set(), "b": {"m1"}, "c": {"m2"}}, ["a"]),
        ({"a": {"m1"}, "b": set(), "c": {"m2"}}, ["b"]),
    ],
)
def test_zero_kill_tests_reports_the_test_with_the_empty_kill_set(
    kills_by_test: dict[str, set[str]], expected: list[str]
) -> None:
    """The empty-kill-set test is reported wherever it sits in the mapping."""
    assert zero_kill_tests(kills_by_test) == expected


def test_equal_kill_sets_report_the_later_test_as_subsumed_only_once() -> None:
    """Two tests with equal kill sets yield one pair: the later covered by the earlier."""
    kills_by_test = {"A": {"m1", "m2"}, "B": {"m1", "m2"}}
    assert subsumed_tests(kills_by_test) == [("B", "A")]


def test_subsumption_follows_kill_set_membership_not_kill_set_size() -> None:
    """A smaller kill set that is not a subset is not reported as subsumed."""
    kills_by_test = {"A": set(), "B": {"m1"}, "C": {"m1", "m2"}, "D": {"m3"}}
    assert subsumed_tests(kills_by_test) == [("B", "C")]
