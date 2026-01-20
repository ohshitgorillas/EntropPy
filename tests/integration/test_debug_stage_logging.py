"""Tests for debug logging at each pipeline stage."""

import pytest

from entroppy.platforms import get_platform_backend
from entroppy.processing.pipeline_stages import run_stage_3_6_solver
from entroppy.processing.stages import load_dictionaries
from entroppy.reports.debug_typos import _build_typo_lifecycle_from_state

from tests.integration.conftest import (
    _create_test_config,
    _run_full_pipeline,
    _run_pipeline_to_stage_2,
    _run_pipeline_to_stage_3_6,
)


@pytest.mark.slow
def test_debug_word_logging_during_dict_loading(tmp_path, log_capture):
    """Regression test: Verify debug word logging appears during Stage 1 (dict loading).

    This test verifies that when debug_words is set and debug=True, debug word
    logging messages appear during the dictionary loading phase.
    """
    config = _create_test_config(
        tmp_path,
        words="the\nthen\nthere\nthem\nthey\nbathe\nwhether\nweather\n",
        top_n=100,
    )

    # Run dictionary loading (Stage 1)
    load_dictionaries(config, verbose=False)

    # Get captured log text
    log_text = log_capture.getvalue()
    assert "[DEBUG WORD: 'the']" in log_text, (
        f"Expected debug word logging for 'the' in Stage 1, but not found. "
        f"Captured messages:\n{log_text}"
    )


@pytest.mark.parametrize(
    "stage_num,log_type",
    [
        pytest.param(2, "word", marks=pytest.mark.slow),
        pytest.param(2, "typo", marks=pytest.mark.slow),
        pytest.param(3, "word", marks=pytest.mark.slow),
        pytest.param(3, "typo", marks=pytest.mark.slow),
        pytest.param(4, "word", marks=pytest.mark.slow),
        pytest.param(4, "typo", marks=pytest.mark.slow),
        pytest.param(5, "word", marks=pytest.mark.slow),
        pytest.param(5, "typo", marks=pytest.mark.slow),
        pytest.param(6, "word", marks=pytest.mark.slow),
        pytest.param(6, "typo", marks=pytest.mark.slow),
        pytest.param(7, "word", marks=pytest.mark.slow),
        pytest.param(7, "typo", marks=pytest.mark.slow),
    ],
)
def test_debug_logging_appears_in_stage(stage_num, log_type, tmp_path, log_capture):
    """Regression test: Verify debug word/typo logging appears during each stage.

    This parametrized test replaces individual tests for stages 2-7, checking both
    debug word and debug typo logging at each stage.
    """
    if stage_num == 2:
        config = _create_test_config(tmp_path, words="the\n", top_n=10)
        _run_pipeline_to_stage_2(config)
        log_limit = 500
    elif stage_num == 7:
        config = _create_test_config(
            tmp_path, words="the\n", platform="qmk", max_corrections=1000, max_iterations=2
        )
        _run_full_pipeline(config)
        log_limit = 1000
    else:
        config = _create_test_config(
            tmp_path, words="the\n", platform="qmk", max_corrections=1000, max_iterations=2
        )
        _run_pipeline_to_stage_3_6(config)
        log_limit = 1000

    log_text = log_capture.getvalue()
    if log_type == "word":
        if stage_num == 7:
            assert "[DEBUG WORD:" in log_text and f"[Stage {stage_num}]" in log_text, (
                f"Expected debug word logging in Stage {stage_num}, but not found. "
                f"Captured messages:\n{log_text[:log_limit]}"
            )
        else:
            assert "[DEBUG WORD: 'the']" in log_text and f"[Stage {stage_num}]" in log_text, (
                f"Expected debug word logging for 'the' in Stage {stage_num}, but not found. "
                f"Captured messages:\n{log_text[:log_limit]}"
            )
    else:  # log_type == "typo"
        assert "[DEBUG TYPO:" in log_text and f"[Stage {stage_num}]" in log_text, (
            f"Expected debug typo logging in Stage {stage_num}, but not found. "
            f"Captured messages:\n{log_text[:log_limit]}"
        )


@pytest.mark.slow
def test_debug_typo_report_excludes_unrelated_patterns(tmp_path):
    """Regression test: Debug typo reports should not include unrelated patterns.

    This test ensures that when debugging a specific typo (e.g., "teh"), patterns
    extracted from unrelated corrections (e.g., "mte → met" from "mtehod" and
    "mteal") do NOT appear in the debug report for that typo.

    The fix ensures that pattern validations/extractions are only included if the
    debug typo appears in one of the occurrence typos (original corrections), not
    as a substring of the pattern itself.
    """
    # Include words that will generate unrelated typos:
    # - "the" → generates "teh" (the debug typo we care about)
    # - "method" → generates "mtehod" (unrelated, can create pattern "mte → met")
    # - "metal" → generates "mteal" (unrelated, can create pattern "mte → met")
    config = _create_test_config(
        tmp_path,
        words="the\nmethod\nmetal\n",
        debug_words=None,
        debug_typos=["teh"],  # Debug typo "teh" (from "the")
        platform="qmk",
        top_n=100,
        verbose=False,  # Disable verbose for cleaner test output
        max_corrections=1000,
        max_iterations=5,  # Allow enough iterations for pattern generalization
    )

    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    solver_result, state = run_stage_3_6_solver(
        typo_result, dict_data, platform, config, verbose=False, report_data=None
    )

    # Check that pattern validations/extractions for "teh" do NOT include unrelated patterns
    # like "mte → met" which come from "mtehod" and "mteal"
    # The pattern "mte → met" has occurrences like "mtehod" and "mteal", which are typos
    # of "method" and "metal", not "the". Even though "mtehod" contains "teh" as a substring,
    # it's not actually related to the debug typo "teh" (which comes from "the").
    debug_typo = "teh"
    unrelated_pattern_typo = "mte"
    unrelated_pattern_word = "met"

    # Build the debug report lifecycle for "teh" to verify the fix works
    # The fix should exclude unrelated patterns even if they contain the debug typo as substring
    lifecycle = _build_typo_lifecycle_from_state(
        debug_typo, state, state.debug.debug_trace, config.debug_typo_matcher
    )

    # Check that the unrelated pattern "mte → met" does NOT appear in the lifecycle
    unrelated_patterns_in_report = []
    for iteration_data in lifecycle.iterations.values():
        # Check pattern validations
        for validation in iteration_data.pattern_validations:
            if (
                validation.typo_pattern == unrelated_pattern_typo
                and validation.word_pattern == unrelated_pattern_word
            ):
                unrelated_patterns_in_report.append(
                    f"Pattern validation '{unrelated_pattern_typo} → "
                    f"{unrelated_pattern_word}' incorrectly included in debug report for '{debug_typo}'"
                )

        # Check pattern extractions
        for extraction in iteration_data.pattern_extractions:
            if (
                extraction.typo_pattern == unrelated_pattern_typo
                and extraction.word_pattern == unrelated_pattern_word
            ):
                unrelated_patterns_in_report.append(
                    f"Pattern extraction '{unrelated_pattern_typo} → "
                    f"{unrelated_pattern_word}' incorrectly included in debug report for '{debug_typo}'"
                )

    assert len(unrelated_patterns_in_report) == 0, (
        f"Found {len(unrelated_patterns_in_report)} unrelated pattern(s) incorrectly included "
        f"in debug report for '{debug_typo}'. "
        f"This indicates the filtering logic is not working correctly. "
        f"Issues:\n" + "\n".join(f"  - {v}" for v in unrelated_patterns_in_report)
    )
