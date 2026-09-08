"""Debug typo lifecycle report generation."""

from pathlib import Path
from typing import TYPE_CHECKING

from entroppy.core import BoundaryType
from entroppy.core.patterns.data_models import (
    IterationData,
    PlatformConflict,
    TypoLifecycle,
)
from entroppy.reports.debug_report_writers import (
    write_typo_report_from_lifecycle,
)
from entroppy.resolution.state import DebugTraceEntry
from entroppy.utils.debug import DebugTypoMatcher

if TYPE_CHECKING:
    from entroppy.resolution.state import DictionaryState


def _get_solver_events_for_typo(
    typo: str, debug_trace: list[DebugTraceEntry]
) -> list[DebugTraceEntry]:
    """Get solver events for a specific typo."""
    return [e for e in debug_trace if e.typo == typo]


def _is_pattern_relevant_to_typo(
    pattern: str,
    occurrences: list[tuple[str, str, BoundaryType]],
    debug_typo: str,
) -> bool:
    """Check if a pattern is relevant to a debug typo.

    A pattern is relevant if:
    1. The debug typo itself appears in the pattern's occurrences
    2. The pattern could have been derived from the debug typo

    Args:
        pattern: The pattern string (e.g., "*oin")
        occurrences: List of (typo, word, boundary) tuples that match this pattern
        debug_typo: The typo we're debugging (e.g., "toin")

    Returns:
        True if the pattern is relevant to the debug typo
    """
    debug_typo_lower = debug_typo.lower()

    # Check if the debug typo appears in any of the occurrences
    for typo_occ, _, _ in occurrences:
        if typo_occ.lower() == debug_typo_lower:
            return True

    # Check if the pattern could match the debug typo
    # Remove wildcards and check if the core pattern appears in the debug typo
    pattern_core = pattern.replace("*", "").lower()
    if pattern_core and pattern_core in debug_typo_lower:
        return True

    return False


def _add_extractions_to_iterations(
    typo: str,
    extractions: list,
    iterations_map: dict[int, IterationData],
) -> None:
    """Add pattern extractions to iterations map."""
    for extraction in extractions:
        # Convert occurrences from (typo, word, boundary_str) to Correction format
        converted_occurrences = [
            (typo_occ, word_occ, BoundaryType(boundary_occ))
            for typo_occ, word_occ, boundary_occ in extraction.occurrences
        ]

        # Check if this pattern is relevant to the debug typo
        if _is_pattern_relevant_to_typo(extraction.typo_pattern, converted_occurrences, typo):
            iteration = extraction.iteration or 0
            if iteration not in iterations_map:
                iterations_map[iteration] = IterationData(iteration=iteration)
            iterations_map[iteration].pattern_extractions.append(extraction)


def _add_validations_to_iterations(
    typo: str,
    validations: list,
    iterations_map: dict[int, IterationData],
) -> None:
    """Add pattern validations to iterations map."""
    for validation in validations:
        if not validation.occurrences:
            continue

        # Convert occurrences from (typo, word) to Correction format
        # Use validation.boundary converted to BoundaryType
        converted_occurrences = [
            (typo_occ, word_occ, BoundaryType(validation.boundary))
            for typo_occ, word_occ in validation.occurrences
        ]

        # Check if this pattern is relevant to the debug typo
        if _is_pattern_relevant_to_typo(validation.typo_pattern, converted_occurrences, typo):
            iteration = validation.iteration or 0
            if iteration not in iterations_map:
                iterations_map[iteration] = IterationData(iteration=iteration)
            iterations_map[iteration].pattern_validations.append(validation)


def _add_solver_events_to_iterations(
    solver_events: list[DebugTraceEntry],
    iterations_map: dict[int, IterationData],
) -> None:
    """Add solver events to iterations map."""
    for entry in solver_events:
        iteration = entry.iteration
        if iteration not in iterations_map:
            iterations_map[iteration] = IterationData(iteration=iteration)
        iterations_map[iteration].solver_events.append(entry)


def _add_platform_conflicts_to_iterations(
    typo: str,
    conflicts: list[PlatformConflict],
    iterations_map: dict[int, IterationData],
) -> None:
    """Add platform conflicts to iterations map."""
    for conflict in conflicts:
        if conflict.typo == typo:
            iteration = conflict.iteration or 0
            if iteration not in iterations_map:
                iterations_map[iteration] = IterationData(iteration=iteration)
            iterations_map[iteration].platform_conflicts.append(conflict)


def _build_typo_lifecycle_from_state(
    typo: str,
    state: "DictionaryState",
    debug_trace: list[DebugTraceEntry],
    debug_typo_matcher: DebugTypoMatcher | None = None,
) -> TypoLifecycle:
    """Build TypoLifecycle object from structured data in state.

    Args:
        typo: The typo to build lifecycle for
        state: Dictionary state with structured debug data
        debug_trace: Debug trace entries
        debug_typo_matcher: Optional matcher for debug typo patterns

    Returns:
        TypoLifecycle object with all events organized by iteration
    """
    lifecycle = TypoLifecycle(typo=typo)

    # Get solver events for this typo
    solver_events = _get_solver_events_for_typo(typo, debug_trace)

    # Get matched patterns
    if debug_typo_matcher and solver_events:
        boundary = solver_events[0].boundary
        if boundary is not None:
            lifecycle.matched_patterns = list(
                debug_typo_matcher.get_matching_patterns(typo, boundary)
            )

    # Get target word from solver events
    if solver_events:
        lifecycle.target_word = solver_events[0].word

    # Organize structured data by iteration
    iterations_map: dict[int, IterationData] = {}

    # Process pattern extractions
    _add_extractions_to_iterations(typo, state.debug.pattern_extractions, iterations_map)

    # Process pattern validations
    _add_validations_to_iterations(typo, state.debug.pattern_validations, iterations_map)

    # Add solver events to iterations
    _add_solver_events_to_iterations(solver_events, iterations_map)

    # Process platform conflicts
    _add_platform_conflicts_to_iterations(typo, state.debug.platform_conflicts, iterations_map)

    lifecycle.iterations = iterations_map
    return lifecycle


def _get_debug_typos_from_matcher(
    debug_typo_matcher: DebugTypoMatcher,
) -> set[str]:
    """Extract the user-specified debug typos from the matcher.

    Args:
        debug_typo_matcher: The debug typo matcher containing user patterns

    Returns:
        Set of debug typo strings to generate reports for
    """
    debug_typos: set[str] = set()

    # Add exact patterns
    debug_typos.update(debug_typo_matcher.exact_patterns)

    # Add boundary-specific exact patterns
    debug_typos.update(debug_typo_matcher.left_boundary_patterns)
    debug_typos.update(debug_typo_matcher.right_boundary_patterns)
    debug_typos.update(debug_typo_matcher.both_boundary_patterns)

    # For wildcard patterns, extract the core pattern (remove * and boundaries)
    # These represent the user's intent to debug typos matching these patterns
    for pattern in debug_typo_matcher.wildcard_originals:
        core = pattern.replace("*", "").strip(":")
        if core:
            debug_typos.add(core)

    for pattern in debug_typo_matcher.left_wildcard_originals:
        core = pattern.replace("*", "").strip(":")
        if core:
            debug_typos.add(core)

    for pattern in debug_typo_matcher.right_wildcard_originals:
        core = pattern.replace("*", "").strip(":")
        if core:
            debug_typos.add(core)

    for pattern in debug_typo_matcher.both_wildcard_originals:
        core = pattern.replace("*", "").strip(":")
        if core:
            debug_typos.add(core)

    return debug_typos


def _generate_reports_from_debug_typos(
    debug_typos: set[str],
    state: "DictionaryState",
    debug_trace: list[DebugTraceEntry],
    debug_typo_matcher: DebugTypoMatcher | None,
    report_dir: Path,
) -> None:
    """Generate reports for user-specified debug typos.

    Args:
        debug_typos: Set of typos to generate reports for
        state: Dictionary state with structured debug data
        debug_trace: Debug trace entries from solver
        debug_typo_matcher: Optional matcher for debug typo patterns
        report_dir: Directory to write reports to
    """
    for typo in sorted(debug_typos):
        lifecycle = _build_typo_lifecycle_from_state(typo, state, debug_trace, debug_typo_matcher)
        filepath = report_dir / f"debug_typo_{typo}.txt"
        write_typo_report_from_lifecycle(lifecycle, filepath)


def _generate_from_structured_data(
    state: "DictionaryState",
    debug_trace: list[DebugTraceEntry],
    debug_typo_matcher: DebugTypoMatcher | None,
    report_dir: Path,
) -> None:
    """Generate reports from structured data in state.

    Args:
        state: Dictionary state with structured debug data
        debug_trace: Debug trace entries from solver
        debug_typo_matcher: Optional matcher for debug typo patterns
        report_dir: Directory to write reports to
    """
    if not debug_typo_matcher:
        return  # No debug typos specified, nothing to report

    # Get the user-specified debug typos from the matcher
    debug_typos = _get_debug_typos_from_matcher(debug_typo_matcher)

    # Generate one report per user-specified debug typo
    _generate_reports_from_debug_typos(
        debug_typos, state, debug_trace, debug_typo_matcher, report_dir
    )


def generate_debug_typos_report(
    debug_trace: list[DebugTraceEntry],
    report_dir: Path,
    debug_typo_matcher: DebugTypoMatcher | None = None,
    state: "DictionaryState | None" = None,
) -> None:
    """Generate debug typo lifecycle reports (one file per typo).

    Args:
        debug_messages: Stage 2 debug messages (unused, kept for API compatibility)
        debug_trace: Debug trace entries from solver
        report_dir: Directory to write reports to
        debug_typo_matcher: Optional matcher for debug typo patterns
        state: Dictionary state with structured debug data (required)
    """
    if not state:
        return  # Cannot generate reports without structured data

    _generate_from_structured_data(state, debug_trace, debug_typo_matcher, report_dir)
