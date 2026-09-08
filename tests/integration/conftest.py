"""Shared fixtures and helper functions for debug logging tests."""

import io

from loguru import logger
import pytest

from entroppy.core import Config
from entroppy.platforms import get_platform_backend
from entroppy.processing.pipeline_stages import run_stage_3_6_solver, run_stage_7_ranking
from entroppy.processing.stages import generate_typos, load_dictionaries
from entroppy.utils.debug import DebugTypoMatcher
from entroppy.utils.logging import setup_logger


@pytest.fixture
def log_capture():
    """Fixture that captures log output and cleans up."""
    setup_logger(verbose=True, debug=True)
    log_capture = io.StringIO()
    handler_id = logger.add(log_capture, level="DEBUG", format="{message}")
    yield log_capture
    logger.remove(handler_id)


@pytest.fixture
def nested_formatted_typos() -> list[str]:
    """Four formatted typos: entry 0 is a substring of entries 1, 2 and 3."""
    return ["aemr", "baemr", "caemr", "daemr"]


def _create_test_config(
    tmp_path,
    words="the",
    debug_words=None,
    debug_typos=None,
    platform="espanso",
    top_n=10,
    verbose=True,
    **kwargs,
) -> Config:
    """Unified helper function to create test config with files and settings.

    Args:
        tmp_path: Temporary directory path for test files
        words: Words to include in the dictionary (default: "the")
        debug_words: List of debug words (default: ["the"] if words contains "the")
        debug_typos: List of debug typos (default: ["hte"] if words contains "the")
        platform: Platform name (default: "espanso", can be "qmk")
        top_n: Top N words to process (default: 10)
        verbose: Verbose logging (default: True)
        **kwargs: Additional config parameters (max_corrections, max_iterations, etc.)

    Returns:
        Config object with test files and settings
    """
    exclude_file = tmp_path / "exclude.txt"
    exclude_file.write_text("")

    include_file = tmp_path / "include.txt"
    include_file.write_text(words if isinstance(words, str) else "\n".join(words))

    # Set defaults based on common test patterns
    if debug_words is None:
        debug_words = ["the"] if "the" in words else []
    if debug_typos is None:
        debug_typos = ["hte"] if "the" in words else []

    config = Config(
        exclude=str(exclude_file),
        include=str(include_file),
        debug_words=debug_words,
        debug_typos=debug_typos,
        debug=True,
        verbose=verbose,
        top_n=top_n,
        jobs=1,
        platform=platform,
        **kwargs,
    )

    # Manually create debug_typo_matcher if debug_typos are provided
    if config.debug_typos:
        config.debug_typo_matcher = DebugTypoMatcher.from_patterns(config.debug_typos)

    return config


def _run_pipeline_to_stage_2(config):
    """Helper to run pipeline through Stage 2 (typo generation).

    Returns:
        tuple: (dict_data, typo_result)
    """
    dict_data = load_dictionaries(config, verbose=False)
    typo_result = generate_typos(dict_data, config, verbose=False)
    return dict_data, typo_result


def _run_pipeline_to_stage_3_6(config):
    """Helper to run pipeline through Stage 3-6 (solver).

    Returns:
        tuple: (solver_result, state)
    """
    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    solver_result, state = run_stage_3_6_solver(
        typo_result, dict_data, platform, config, verbose=False, report_data=None
    )
    return solver_result, state


def _run_full_pipeline(config):
    """Helper to run full pipeline through Stage 7 (ranking).

    Returns:
        tuple: (solver_result, state, constraints)
    """
    dict_data, typo_result = _run_pipeline_to_stage_2(config)
    platform = get_platform_backend(config.platform)
    solver_result, state = run_stage_3_6_solver(
        typo_result, dict_data, platform, config, verbose=False, report_data=None
    )
    constraints = platform.get_constraints()
    run_stage_7_ranking(
        solver_result,
        state,
        dict_data,
        platform,
        config,
        constraints,
        verbose=False,
        report_data=None,
    )
    return solver_result, state, constraints
