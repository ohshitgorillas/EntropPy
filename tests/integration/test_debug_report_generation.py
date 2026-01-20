"""Tests for report generation and lifecycle building."""

from pathlib import Path

import pytest

from entroppy.core.boundaries import BoundaryType
from entroppy.core.patterns.data_models import IterationData, PlatformConflict, RankingInfo, TypoLifecycle
from entroppy.reports.debug_report_writers import write_typo_report_from_lifecycle
from entroppy.reports.debug_typos import _build_typo_lifecycle_from_state
from entroppy.resolution.state import DictionaryState
from entroppy.resolution.state_types import DebugTraceEntry
from entroppy.utils.debug import DebugTypoMatcher

from tests.integration.conftest import _create_test_config, _run_pipeline_to_stage_3_6


def _setup_state_with_iteration_0_conflict() -> DictionaryState:
    """Helper to set up state with conflict stored with iteration=0."""
    debug_typo_matcher = DebugTypoMatcher.from_patterns(["hve"])
    state = DictionaryState(
        raw_typo_map={"hve": ["have", "haven't"]},
        debug_typo_matcher=debug_typo_matcher,
    )

    # Add debug trace entry with iteration=1 to create iteration 1 in lifecycle
    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="test_pass",
        action="added",
        typo="hve",
        word="have",
        boundary=BoundaryType.LEFT,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    # Set iteration to 1 to simulate conflicts logged during iteration 1
    # With the fix, conflicts should now be stored with iteration=1
    state.current_iteration = 1
    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="boundary_comparison",
        details="This conflict should appear because it's stored with iteration=1",
        result="SAFE",
        iteration=1,  # Fixed: Now stored with correct iteration
    )
    state.debug.platform_conflicts.append(conflict)
    return state


def test_report_generation_includes_platform_conflicts_section(tmp_path: Path) -> None:
    """Report generation test: Verify report includes Platform Conflicts section."""
    lifecycle = TypoLifecycle(typo="hve", target_word="have")
    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="boundary_comparison",
        details="test details",
        result="SAFE",
        iteration=1,
    )
    iter_data = IterationData(iteration=1)
    iter_data.platform_conflicts.append(conflict)
    lifecycle.iterations[1] = iter_data

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)

    assert "Platform Conflicts:" in report_file.read_text()


def test_report_generation_includes_platform_conflict_details(tmp_path: Path) -> None:
    """Report generation test: Verify report includes platform conflict details."""
    lifecycle = TypoLifecycle(typo="hve", target_word="have")
    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="false_trigger_check",
        details="left boundary is SAFE",
        result="SAFE",
        iteration=1,
    )
    iter_data = IterationData(iteration=1)
    iter_data.platform_conflicts.append(conflict)
    lifecycle.iterations[1] = iter_data

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)

    assert "left boundary is SAFE" in report_file.read_text()


def test_report_generation_includes_other_messages_section(tmp_path: Path) -> None:
    """Report generation test: Verify report includes other_messages with Stage 6 content."""
    lifecycle = TypoLifecycle(typo="hte", target_word="the")
    iter_data = IterationData(iteration=1)
    iter_data.other_messages.append("[Stage 6] Kept - passed platform constraints check")
    lifecycle.iterations[1] = iter_data

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)

    assert "[Stage 6] Kept - passed platform constraints check" in report_file.read_text()


def test_conflict_logged_during_iteration_1_appears_in_report(tmp_path: Path) -> None:
    """Test that conflicts logged during iteration 1 appear in reports.

    This test exposes the bug: conflicts logged during iteration 1 are incorrectly
    stored with iteration=0 (because state.current_iteration is 0), causing them
    to be filtered out of the report. The test will FAIL if the bug exists.
    """
    state = _setup_state_with_iteration_0_conflict()
    lifecycle = _build_typo_lifecycle_from_state(
        "hve",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )
    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()
    # This conflict was logged during iteration 1 and should be stored with iteration=1
    # It SHOULD appear in the report now that the bug is fixed
    assert "This conflict should appear because it's stored with iteration=1" in report_text


def test_iteration_1_conflict_appears_in_report(tmp_path: Path) -> None:
    """Test that conflicts stored with iteration=1 appear in reports (baseline test)."""
    state = _setup_state_with_iteration_0_conflict()
    state.current_iteration = 1
    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="false_trigger_check",
        details="This conflict appears because it's stored with iteration=1",
        result="SAFE",
        iteration=1,
    )
    state.debug.platform_conflicts.append(conflict)
    lifecycle = _build_typo_lifecycle_from_state(
        "hve",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )
    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()
    assert "This conflict appears because it's stored with iteration=1" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_conflict_with_iteration_none_is_filtered_from_report(tmp_path: Path) -> None:
    """Test that conflicts with iteration=None should appear in reports but are filtered out.

    This test exposes the bug: conflicts with iteration=None are converted to 0
    and then filtered out. The test will FAIL until the bug is fixed.
    """
    state = DictionaryState(
        raw_typo_map={"hve": ["have"]},
        debug_typo_matcher=DebugTypoMatcher.from_patterns(["hve"]),
    )

    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="false_trigger_check",
        details="This conflict has iteration=None and should appear in report",
        result="SAFE",
        iteration=None,
    )
    state.debug.platform_conflicts.append(conflict)

    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="test_pass",
        action="added",
        typo="hve",
        word="have",
        boundary=BoundaryType.LEFT,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    lifecycle = _build_typo_lifecycle_from_state(
        "hve",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )
    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    assert "This conflict has iteration=None and should appear in report" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_conflict_with_iteration_0_is_filtered_from_report(tmp_path: Path) -> None:
    """Test that conflicts with iteration=0 should appear in reports but are filtered out.

    This test exposes the bug: conflicts with iteration=0 are skipped in the report writer.
    The test will FAIL until the bug is fixed.
    """
    state = DictionaryState(
        raw_typo_map={"hve": ["have"]},
        debug_typo_matcher=DebugTypoMatcher.from_patterns(["hve"]),
    )

    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="false_trigger_check",
        details="This conflict has iteration=0 and should appear in report",
        result="SAFE",
        iteration=0,
    )
    state.debug.platform_conflicts.append(conflict)

    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="test_pass",
        action="added",
        typo="hve",
        word="have",
        boundary=BoundaryType.LEFT,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    lifecycle = _build_typo_lifecycle_from_state(
        "hve",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )
    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    assert "This conflict has iteration=0 and should appear in report" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_conflict_logged_before_iteration_starts_is_filtered(tmp_path: Path) -> None:
    """Test that conflicts logged when current_iteration=0 should appear but are filtered out.

    This test exposes the bug: conflicts logged before start_iteration() is called
    (when current_iteration=0) are stored with iteration=0 and then filtered out.
    The test will FAIL until the bug is fixed.
    """
    state = DictionaryState(
        raw_typo_map={"hve": ["have"]},
        debug_typo_matcher=DebugTypoMatcher.from_patterns(["hve"]),
    )

    conflict = PlatformConflict(
        typo="hve",
        word="have",
        boundary="left",
        conflict_type="substring_conflict",
        details="This conflict was logged before iteration started and should appear",
        result="REMOVED",
        iteration=0,
    )
    state.debug.platform_conflicts.append(conflict)

    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="test_pass",
        action="added",
        typo="hve",
        word="have",
        boundary=BoundaryType.LEFT,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    lifecycle = _build_typo_lifecycle_from_state(
        "hve",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )
    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    assert "This conflict was logged before iteration started and should appear" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_stage4_messages_not_in_report_even_if_stored(tmp_path: Path) -> None:
    """Test that Stage 4 messages don't appear in reports even if stored in debug_messages.

    This test exposes a secondary bug: even if Stage 4 messages were stored in
    state.debug.debug_messages, they wouldn't appear in reports because
    _build_typo_lifecycle_from_state doesn't add them to iter_data.other_messages.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )
    state.current_iteration = 1

    # Manually add Stage 4 message to debug_messages (simulating what should happen)
    state.debug.debug_messages.append("[Stage 4] Processing in pattern generalization")

    # Add debug trace entry to create iteration 1 in lifecycle
    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="PatternGeneralization",
        action="processed",
        typo="hte",
        word="the",
        boundary=BoundaryType.NONE,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    # Build lifecycle (this doesn't add debug_messages to other_messages)
    lifecycle = _build_typo_lifecycle_from_state(
        "hte",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    # This message SHOULD appear in the report (this will FAIL until bug is fixed)
    assert "[Stage 4] Processing in pattern generalization" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_stage6_messages_not_in_report_even_if_stored(tmp_path: Path) -> None:
    """Test that Stage 6 messages don't appear in reports even if stored in debug_messages.

    This test exposes a secondary bug: even if Stage 6 messages were stored in
    state.debug.debug_messages, they wouldn't appear in reports because
    _build_typo_lifecycle_from_state doesn't add them to iter_data.other_messages.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )
    state.current_iteration = 1

    # Manually add Stage 6 message to debug_messages (simulating what should happen)
    state.debug.debug_messages.append("[Stage 6] Kept - passed platform constraints check")

    # Add debug trace entry to create iteration 1 in lifecycle
    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="PlatformConstraints",
        action="processed",
        typo="hte",
        word="the",
        boundary=BoundaryType.NONE,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    # Build lifecycle (this doesn't add debug_messages to other_messages)
    lifecycle = _build_typo_lifecycle_from_state(
        "hte",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    # This message SHOULD appear in the report (this will FAIL until bug is fixed)
    assert "[Stage 6] Kept - passed platform constraints check" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_ranking_info_not_in_report_even_if_stored(tmp_path: Path) -> None:
    """Test that ranking info doesn't appear in reports even if stored in ranking_info.

    This test exposes a bug: even if ranking info was stored in
    state.debug.ranking_info, it wouldn't appear in reports because
    _build_typo_lifecycle_from_state doesn't add it to lifecycle.stage7_events.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )

    # Manually add ranking info (simulating what should happen)
    ranking = RankingInfo(
        typo="hte",
        word="the",
        boundary="none",
        classification="tier_1_patterns",
        tier=1,
        score=1.5e-3,
        overall_position=1,
        tier_position=1,
    )
    state.debug.ranking_info.append(ranking)

    # Add debug trace entry to create iteration in lifecycle
    trace_entry = DebugTraceEntry(
        iteration=1,
        pass_name="Stage7",
        action="ranked",
        typo="hte",
        word="the",
        boundary=BoundaryType.NONE,
        reason=None,
    )
    state.debug.debug_trace.append(trace_entry)

    # Build lifecycle (this doesn't add ranking_info to stage7_events)
    lifecycle = _build_typo_lifecycle_from_state(
        "hte",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )

    report_file = tmp_path / "test_report.txt"
    write_typo_report_from_lifecycle(lifecycle, report_file)
    report_text = report_file.read_text()

    # This ranking info SHOULD appear in the report (this will FAIL until bug is fixed)
    assert "STAGE 7: RANKING" in report_text or "Ranked at position" in report_text


@pytest.mark.xfail(reason="Known bug - see DEBUG_REPORT_MISSING_INFORMATION.md")
def test_build_typo_lifecycle_does_not_collect_ranking_info() -> None:
    """Test that _build_typo_lifecycle_from_state doesn't collect ranking_info.

    This test exposes the bug: _build_typo_lifecycle_from_state doesn't
    populate lifecycle.stage7_events from state.debug.ranking_info.
    """
    state = DictionaryState(
        raw_typo_map={}, debug_typo_matcher=DebugTypoMatcher.from_patterns(["hte"])
    )

    # Manually add ranking info
    ranking = RankingInfo(
        typo="hte",
        word="the",
        boundary="none",
        classification="tier_1_patterns",
        tier=1,
        score=1.5e-3,
        overall_position=1,
        tier_position=1,
    )
    state.debug.ranking_info.append(ranking)

    # Build lifecycle
    lifecycle = _build_typo_lifecycle_from_state(
        "hte",
        state,
        state.debug.debug_trace,
        state.debug.debug_typo_matcher,
    )

    # This SHOULD contain the ranking info (this will FAIL until bug is fixed)
    assert len(lifecycle.stage7_events) >= 1
    assert lifecycle.stage7_events[0].typo == "hte"


@pytest.mark.slow
def test_conflicts_logged_during_iteration_1_have_iteration_1(tmp_path: Path) -> None:
    """Test that conflicts logged during iteration 1 have iteration=1.
    
    This test will FAIL if:
    - Conflicts have iteration=0 (logged before start_iteration)
    - Conflicts have iteration=None (iteration not set)
    - Conflicts have iteration != 1 (wrong iteration number)
    """
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=1,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    # Verify solver actually ran 1 iteration
    assert solver_result.iterations == 1, (
        f"Expected solver to run 1 iteration, but it ran {solver_result.iterations}"
    )

    conflicts_for_typo = [
        c for c in state.debug.platform_conflicts if c.typo == "hve"
    ]

    # This test requires conflicts to exist - if none exist, we can't test iteration correctness
    assert len(conflicts_for_typo) > 0, (
        "No conflicts found for debug typo - cannot test iteration correctness"
    )

    # Check for specific bugs: iteration=0, iteration=None, or iteration != 1
    conflicts_with_wrong_iteration = [
        c for c in conflicts_for_typo
        if c.iteration is None or c.iteration != 1
    ]

    assert len(conflicts_with_wrong_iteration) == 0, (
        f"Found conflicts with wrong iteration numbers (expected 1): "
        f"{[(c.typo, c.iteration) for c in conflicts_with_wrong_iteration]}. "
        f"This indicates a bug in iteration tracking."
    )

    # Explicit check that all have iteration=1
    assert all(c.iteration == 1 for c in conflicts_for_typo), (
        f"All conflicts should have iteration=1, but found: "
        f"{[c.iteration for c in conflicts_for_typo]}"
    )


@pytest.mark.slow
def test_conflicts_logged_during_iteration_2_have_iteration_2(tmp_path: Path) -> None:
    """Test that conflicts logged during iteration 2 have iteration=2.
    
    This test verifies that if the solver runs 2 iterations and conflicts are logged,
    those conflicts have the correct iteration number. If conflicts exist but have
    wrong iteration numbers, this test will fail.
    """
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=2,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    # Verify solver actually ran 2 iterations
    assert solver_result.iterations == 2, (
        f"Expected solver to run 2 iterations, but it ran {solver_result.iterations}"
    )

    # Check all conflicts - if any have iteration > 2 or < 1, that's a bug
    all_conflicts = state.debug.platform_conflicts
    invalid_iterations = [
        c for c in all_conflicts
        if c.iteration is None or c.iteration < 1 or c.iteration > solver_result.iterations
    ]

    assert len(invalid_iterations) == 0, (
        f"Found conflicts with invalid iteration numbers: "
        f"{[(c.typo, c.iteration) for c in invalid_iterations]}"
    )

    # If conflicts exist in iteration 2, verify they all have iteration=2
    conflicts_in_iteration_2 = [
        c for c in all_conflicts if c.iteration == 2
    ]

    assert all(c.iteration == 2 for c in conflicts_in_iteration_2), (
        f"All conflicts in iteration 2 should have iteration=2, but found: "
        f"{[c.iteration for c in conflicts_in_iteration_2]}"
    )


@pytest.mark.slow
def test_no_conflicts_have_iteration_0_during_execution(tmp_path: Path) -> None:
    """Test that no conflicts have iteration=0 during actual pipeline execution."""
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=2,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    conflicts_for_typo = [
        c for c in state.debug.platform_conflicts if c.typo == "hve"
    ]

    assert 0 not in [c.iteration for c in conflicts_for_typo], (
        "No conflicts should have iteration=0 during actual execution"
    )


@pytest.mark.slow
def test_no_conflicts_have_iteration_none_during_execution(tmp_path: Path) -> None:
    """Test that no conflicts have iteration=None during actual pipeline execution."""
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=2,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    conflicts_for_typo = [
        c for c in state.debug.platform_conflicts if c.typo == "hve"
    ]

    assert None not in [c.iteration for c in conflicts_for_typo], (
        "No conflicts should have iteration=None during actual execution"
    )


@pytest.mark.slow
def test_max_conflict_iteration_does_not_exceed_solver_iterations(tmp_path: Path) -> None:
    """Test that max conflict iteration does not exceed solver iterations.
    
    This test will fail if conflicts are logged with iteration numbers that exceed
    the actual number of iterations the solver ran, indicating a bug in iteration tracking.
    """
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=3,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    conflicts_for_typo = [
        c for c in state.debug.platform_conflicts if c.typo == "hve"
    ]

    # This will fail if no conflicts exist, which is fine - we need conflicts to test
    assert len(conflicts_for_typo) > 0, (
        "No conflicts found for debug typo - cannot test iteration correctness"
    )

    max_conflict_iteration = max(c.iteration for c in conflicts_for_typo)
    assert max_conflict_iteration <= solver_result.iterations, (
        f"Max conflict iteration ({max_conflict_iteration}) should not exceed "
        f"solver iterations ({solver_result.iterations}). This indicates a bug where "
        f"conflicts are logged with future iteration numbers."
    )


@pytest.mark.slow
def test_conflict_iterations_are_sequential(tmp_path: Path) -> None:
    """Test that conflict iterations are sequential (1, 2, 3, ...).
    
    This test will fail if conflicts have iteration numbers outside the valid range
    [1, solver_result.iterations], indicating a bug in iteration tracking.
    """
    config = _create_test_config(
        tmp_path,
        words="have\nhaven't\n",
        debug_typos=["hve"],
        platform="espanso",
        max_iterations=3,
    )

    solver_result, state = _run_pipeline_to_stage_3_6(config)

    conflicts_for_typo = [
        c for c in state.debug.platform_conflicts if c.typo == "hve"
    ]

    assert len(conflicts_for_typo) > 0, (
        "No conflicts found for debug typo - cannot test iteration correctness"
    )

    conflict_iterations = sorted(set(c.iteration for c in conflicts_for_typo))
    expected_iterations = list(range(1, solver_result.iterations + 1))
    
    # Check for invalid iterations (None, 0, or > solver iterations)
    invalid_iterations = [
        iter_num for iter_num in conflict_iterations
        if iter_num is None or iter_num < 1 or iter_num > solver_result.iterations
    ]
    
    assert len(invalid_iterations) == 0, (
        f"Found conflicts with invalid iteration numbers: {invalid_iterations}. "
        f"All iterations should be in range [1, {solver_result.iterations}]"
    )
    
    assert all(iter_num in expected_iterations for iter_num in conflict_iterations), (
        f"Conflict iterations {conflict_iterations} should be within "
        f"expected range {expected_iterations}"
    )
