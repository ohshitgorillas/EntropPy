"""Parallelized pattern extraction.

This module provides a way to run the pattern extraction process in parallel
using multiprocessing. It is designed to be a drop-in replacement for the
single-threaded find_suffix_patterns and find_prefix_patterns functions.
"""

from multiprocessing import Pool
from typing import TYPE_CHECKING, Any, Callable

from tqdm import tqdm

from entroppy.core.boundaries import BoundaryType
from entroppy.core.patterns.extraction.finder import (
    find_prefix_patterns,
    find_suffix_patterns,
)
from entroppy.core.types import Correction
from entroppy.resolution.state import DictionaryState

if TYPE_CHECKING:
    from entroppy.core import Config


def _run_pattern_extraction_worker(
    args: tuple[
        list[Correction],
        bool,
        "Config",
        Callable[[str, str, BoundaryType], bool] | None,
    ],
) -> tuple[dict[tuple[str, str, BoundaryType], list[Correction]], DictionaryState]:
    """Worker function for parallel pattern extraction.

    Args:
        args: Tuple of arguments for the worker.
            - corrections: Chunk of corrections to process.
            - is_suffix: True for suffix patterns, False for prefix patterns.
            - config: The Config object.
            - is_in_graveyard: Optional function to check if a pattern is in the graveyard.

    Returns:
        A tuple containing:
            - A dict of found patterns.
            - A DictionaryState object with the structured debug data from this worker.
    """
    corrections, is_suffix, config, is_in_graveyard = args
    worker_state = DictionaryState(raw_typo_map={})

    if is_suffix:
        patterns = find_suffix_patterns(
            corrections=corrections,
            debug_typos=config.debug_typos,
            verbose=False,  # Progress bar is handled in the main process
            is_in_graveyard=is_in_graveyard,
            pattern_cache=None,  # Cache is not shared across processes
            debug_typos_exact=config.debug_typos_exact,
            debug_typos_wildcard=config.debug_typos_wildcard,
            state=worker_state,
        )
    else:
        patterns = find_prefix_patterns(
            corrections=corrections,
            debug_typos=config.debug_typos,
            verbose=False,  # Progress bar is handled in the main process
            is_in_graveyard=is_in_graveyard,
            pattern_cache=None,  # Cache is not shared across processes
            debug_typos_exact=config.debug_typos_exact,
            debug_typos_wildcard=config.debug_typos_wildcard,
            state=worker_state,
        )
    return patterns, worker_state


def extract_patterns_parallel(
    corrections: list[Correction],
    is_suffix: bool,
    config: "Config",
    is_in_graveyard: Callable[[str, str, BoundaryType], bool] | None,
    verbose: bool,
) -> tuple[dict[tuple[str, str, BoundaryType], list[Correction]], list[DictionaryState]]:
    """Extracts patterns in parallel and returns the merged results and worker states.

    Args:
        corrections: The full list of corrections to process.
        is_suffix: True for suffix patterns, False for prefix patterns.
        config: The Config object.
        is_in_graveyard: Optional function to check if a pattern is in the graveyard.
        verbose: Whether to show a progress bar.

    Returns:
        A tuple containing:
            - The merged dictionary of all found patterns.
            - A list of the DictionaryState objects from each worker.
    """
    num_chunks = config.jobs
    chunk_size = len(corrections) // num_chunks
    if len(corrections) % num_chunks != 0:
        chunk_size += 1

    chunks = [corrections[i : i + chunk_size] for i in range(0, len(corrections), chunk_size)]

    worker_args = [(chunk, is_suffix, config, is_in_graveyard) for chunk in chunks]

    with Pool(processes=config.jobs) as pool:
        if verbose:
            pattern_type = "suffix" if is_suffix else "prefix"
            results_iter: Any = tqdm(
                pool.imap_unordered(_run_pattern_extraction_worker, worker_args),
                total=len(worker_args),
                desc=f"    Extracting {pattern_type} patterns (parallel)",
                unit="chunk",
                leave=False,
            )
        else:
            results_iter = pool.imap_unordered(_run_pattern_extraction_worker, worker_args)

        all_patterns: dict[tuple[str, str, BoundaryType], list[Correction]] = {}
        worker_states: list[DictionaryState] = []

        for patterns, worker_state in results_iter:
            for key, value in patterns.items():
                if key not in all_patterns:
                    all_patterns[key] = []
                all_patterns[key].extend(value)
            worker_states.append(worker_state)

    return all_patterns, worker_states
