"""Integration tests for resolution passes."""

from pathlib import Path

import pytest

from entroppy.core import Config
from entroppy.core.boundaries import BoundaryType
from entroppy.platforms import get_platform_backend
from entroppy.resolution.passes import (
    PatternGeneralizationPass,
    PlatformConstraintsPass,
    PlatformSubstringConflictPass,
)
from entroppy.resolution.solver import PassContext
from entroppy.resolution.state import DictionaryState
from entroppy.utils.debug import DebugTypoMatcher

from tests.integration.conftest import _run_pipeline_to_stage_2


@pytest.mark.slow
def test_platform_substring_conflict_pass_stores_boundary_comparison(tmp_path: Path) -> None:
    """Minimal integration test: Verify PlatformSubstringConflictPass stores boundary comparison."""
    exclude_file = tmp_path / "exclude.txt"
    exclude_file.write_text("")
    include_file = tmp_path / "include.txt"
    include_file.write_text("have\nhaven't\n")

    config = Config(
        exclude=str(exclude_file),
        include=str(include_file),
        debug_typos=["hve"],
        debug=True,
        verbose=False,
        top_n=100,
        jobs=1,
        platform="qmk",
        max_corrections=1000,
        max_iterations=1,
    )
    config.debug_typo_matcher = DebugTypoMatcher.from_patterns(config.debug_typos)

    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    pass_context = PassContext.from_dictionary_data(
        dictionary_data=dict_data,
        platform=platform,
        min_typo_length=config.min_typo_length,
        collision_threshold=config.freq_ratio,
        jobs=config.jobs,
        verbose=False,
    )
    state = DictionaryState(
        raw_typo_map=typo_result.typo_map,
        debug_words=config.debug_words,
        debug_typo_matcher=config.debug_typo_matcher,
    )

    # Add corrections to trigger boundary comparison logging
    state.add_correction("hve", "have", BoundaryType.LEFT, "test")
    state.add_correction("hve", "haven't", BoundaryType.BOTH, "test")

    PlatformSubstringConflictPass(pass_context).run(state)

    assert (
        len([c for c in state.debug.platform_conflicts if c.conflict_type == "boundary_comparison"])
        >= 1
    )


@pytest.mark.slow
def test_platform_substring_conflict_pass_stores_false_trigger_check(tmp_path: Path) -> None:
    """Minimal integration test: Verify PlatformSubstringConflictPass stores false trigger check."""
    exclude_file = tmp_path / "exclude.txt"
    exclude_file.write_text("")
    include_file = tmp_path / "include.txt"
    include_file.write_text("have\nhaven't\n")

    config = Config(
        exclude=str(exclude_file),
        include=str(include_file),
        debug_typos=["hve"],
        debug=True,
        verbose=False,
        top_n=100,
        jobs=1,
        platform="qmk",
        max_corrections=1000,
        max_iterations=1,
    )
    config.debug_typo_matcher = DebugTypoMatcher.from_patterns(config.debug_typos)

    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    pass_context = PassContext.from_dictionary_data(
        dictionary_data=dict_data,
        platform=platform,
        min_typo_length=config.min_typo_length,
        collision_threshold=config.freq_ratio,
        jobs=config.jobs,
        verbose=False,
    )
    state = DictionaryState(
        raw_typo_map=typo_result.typo_map,
        debug_words=config.debug_words,
        debug_typo_matcher=config.debug_typo_matcher,
    )

    # Add corrections to trigger false trigger check logging
    state.add_correction("hve", "have", BoundaryType.LEFT, "test")
    state.add_correction("hve", "haven't", BoundaryType.BOTH, "test")

    PlatformSubstringConflictPass(pass_context).run(state)

    assert (
        len([c for c in state.debug.platform_conflicts if c.conflict_type == "false_trigger_check"])
        >= 1
    )


@pytest.mark.slow
def test_platform_constraints_pass_stores_stage6_message(tmp_path: Path) -> None:
    """Minimal integration test: Verify PlatformConstraintsPass stores Stage 6 message."""
    exclude_file = tmp_path / "exclude.txt"
    exclude_file.write_text("")
    include_file = tmp_path / "include.txt"
    include_file.write_text("the\n")

    config = Config(
        exclude=str(exclude_file),
        include=str(include_file),
        debug_typos=["hte"],
        debug=True,
        verbose=False,
        top_n=100,
        jobs=1,
        platform="qmk",
        max_corrections=1000,
        max_iterations=1,
    )
    config.debug_typo_matcher = DebugTypoMatcher.from_patterns(config.debug_typos)

    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    pass_context = PassContext.from_dictionary_data(
        dictionary_data=dict_data,
        platform=platform,
        min_typo_length=config.min_typo_length,
        collision_threshold=config.freq_ratio,
        jobs=config.jobs,
        verbose=False,
    )
    state = DictionaryState(
        raw_typo_map=typo_result.typo_map,
        debug_words=config.debug_words,
        debug_typo_matcher=config.debug_typo_matcher,
    )

    # Add correction to trigger platform constraints logging
    state.add_correction("hte", "the", BoundaryType.NONE, "test")

    PlatformConstraintsPass(pass_context).run(state)

    assert len(state.debug.debug_messages) >= 1


@pytest.mark.slow
def test_pattern_generalization_pass_does_not_store_stage4_message(tmp_path: Path) -> None:
    """Minimal integration test: Verify PatternGeneralizationPass doesn't store Stage 4 message.

    This test exposes the bug: PatternGeneralizationPass logs Stage 4 messages but
    doesn't store them in state.debug.debug_messages because it doesn't pass the
    debug_messages parameter to log_if_debug_correction.
    """
    exclude_file = tmp_path / "exclude.txt"
    exclude_file.write_text("")
    include_file = tmp_path / "include.txt"
    include_file.write_text("the\n")

    config = Config(
        exclude=str(exclude_file),
        include=str(include_file),
        debug_typos=["hte"],
        debug=True,
        verbose=False,
        top_n=100,
        jobs=1,
        platform="qmk",
        max_corrections=1000,
        max_iterations=1,
    )
    config.debug_typo_matcher = DebugTypoMatcher.from_patterns(config.debug_typos)

    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    pass_context = PassContext.from_dictionary_data(
        dictionary_data=dict_data,
        platform=platform,
        min_typo_length=config.min_typo_length,
        collision_threshold=config.freq_ratio,
        jobs=config.jobs,
        verbose=False,
    )
    state = DictionaryState(
        raw_typo_map=typo_result.typo_map,
        debug_words=config.debug_words,
        debug_typo_matcher=config.debug_typo_matcher,
    )

    # Add correction to trigger pattern generalization logging
    state.add_correction("hte", "the", BoundaryType.NONE, "test")
    state.current_iteration = 1

    # Run pattern generalization pass
    PatternGeneralizationPass(pass_context).run(state)

    # Check that Stage 4 messages WERE stored (this will FAIL until bug is fixed)
    stage4_messages = [msg for msg in state.debug.debug_messages if "[Stage 4]" in msg]
    assert len(stage4_messages) >= 1
