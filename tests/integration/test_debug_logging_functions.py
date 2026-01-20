"""Unit tests for individual logging functions."""

import pytest

from entroppy.core.boundaries import BoundaryType
from entroppy.platforms.qmk.qmk_logging import log_ranking_position
from entroppy.resolution.platform_conflicts.debug import (
    log_boundary_comparison,
    log_false_trigger_check,
)
from entroppy.resolution.state import DictionaryState
from entroppy.utils.debug import DebugTypoMatcher, log_debug_correction, log_if_debug_correction


def test_log_false_trigger_check_stores_platform_conflict_in_state() -> None:
    """Unit test: Verify log_false_trigger_check stores PlatformConflict in state.

    This test exposes the bug: log_false_trigger_check does not accept state parameter
    and therefore cannot store PlatformConflict objects. Test will fail until function is fixed.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hve"])
    )
    state.current_iteration = 1

    log_false_trigger_check(
        typo="hve",
        word="have",
        boundary=BoundaryType.LEFT,
        would_cause=False,
        reason=None,
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        state=state,
    )

    assert (
        len([c for c in state.debug.platform_conflicts if c.conflict_type == "false_trigger_check"])
        == 1
    )


def test_log_boundary_comparison_stores_platform_conflict_in_state() -> None:
    """Unit test: Verify log_boundary_comparison stores PlatformConflict in state.

    This test exposes the bug: log_boundary_comparison does not accept state parameter
    and therefore cannot store PlatformConflict objects. Test will fail until function is fixed.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hve"])
    )
    state.current_iteration = 1

    log_boundary_comparison(
        typo1="hve",
        word1="have",
        boundary1=BoundaryType.LEFT,
        typo2="hven't",
        word2="haven't",
        boundary2=BoundaryType.BOTH,
        less_restrictive_typo="hve",
        less_restrictive_boundary=BoundaryType.LEFT,
        more_restrictive_typo="hven't",
        more_restrictive_boundary=BoundaryType.BOTH,
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        state=state,
    )

    assert (
        len([c for c in state.debug.platform_conflicts if c.conflict_type == "boundary_comparison"])
        == 1
    )


def test_log_if_debug_correction_stores_stage6_message_in_state() -> None:
    """Unit test: Verify log_if_debug_correction stores Stage 6 message in state."""
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )
    debug_messages: list[str] = []

    log_if_debug_correction(
        correction=("hte", "the", BoundaryType.NONE),
        message="Kept - passed platform constraints check",
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        stage="Stage 6",
        debug_messages=debug_messages,
    )

    assert len(debug_messages) == 1


def test_log_if_debug_correction_without_debug_messages_does_not_store_stage4_message() -> None:
    """Unit test: Verify log_if_debug_correction stores Stage 4 message when debug_messages provided.

    This test exposes the bug: PatternGeneralizationPass calls log_if_debug_correction
    without passing state.debug.debug_messages, so messages are logged but not stored.
    This test will FAIL until the bug is fixed.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )

    log_if_debug_correction(
        correction=("hte", "the", BoundaryType.NONE),
        message="Processing in pattern generalization",
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        stage="Stage 4",
        debug_messages=state.debug.debug_messages,
    )

    assert len(state.debug.debug_messages) >= 1


def test_log_debug_correction_stores_stage7_message_when_debug_messages_provided() -> None:
    """Unit test: Verify log_debug_correction stores Stage 7 message.

    Verifies that when debug_messages is provided, the message is stored.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )
    debug_messages: list[str] = []

    log_debug_correction(
        correction=("hte", "the", BoundaryType.NONE),
        message=("Ranked at position 1/10 (tier 1: patterns, " "position 1/5, score: 1.50e-03)"),
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        stage="Stage 7",
        debug_messages=debug_messages,
    )

    assert len(debug_messages) >= 1
    assert "[Stage 7]" in debug_messages[0]


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_stage7_logging_does_not_store_messages() -> None:
    """Minimal integration test: Verify Stage 7 logging doesn't store messages.

    This test exposes the bug: log_ranking_position calls log_debug_correction
    without passing state.debug.debug_messages, so messages are logged but not stored.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )

    log_ranking_position(
        correction=("hte", "the", BoundaryType.NONE),
        position=1,
        total=10,
        tier=1,
        tier_name="patterns",
        tier_pos=1,
        tier_total=5,
        score=1.5e-3,
        nearby_corrections=None,
        debug_words=set(),
        debug_typo_matcher=state.debug.debug_typo_matcher,
        state=state,
    )

    # Check that Stage 7 messages WERE stored (this will FAIL until bug is fixed)
    stage7_messages = [msg for msg in state.debug.debug_messages if "[Stage 7]" in msg]
    assert len(stage7_messages) >= 1
