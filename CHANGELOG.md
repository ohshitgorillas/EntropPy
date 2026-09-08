## Unreleased

### Fixed
- Reject corrections that replace final 'd' with 's' or 's' with 'd' at word end (e.g. it'd<->it's, he'd<->he's) to avoid t'd<->t's and e'd<->e's
- Fixed circular import issue by refactoring imports in resolution and matching modules to use specific submodule imports
- Refactored `DictionaryState` to use nested `_StateDebug` class to reduce file length below 500 lines
- Updated all code to access debug attributes through `state.debug` namespace
- Fixed missing debug trace entries when corrections are filtered during ranking as "replaced by pattern" - now adds DebugTraceEntry to state.debug.debug_trace so filtered corrections appear in debug reports instead of disappearing without a trace
- Fixed platform conflict iteration number bug: conflicts logged during solver iterations are now stored with the correct iteration number instead of iteration=0, ensuring they appear in debug reports
- Declared `vulture` in `requirements-dev.txt`: the pre-commit gate runs `./venv/bin/vulture`, but nothing installed it, so the gate could not run at all on a fresh checkout
- Documented `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1`, which `pip install -e .` needs on Python 3.13 or newer because PyO3 0.21 refuses newer interpreters; the crate targets the stable ABI, so the built extension is unaffected

### Changed
- Added parallel pattern extraction support with state merging for multiprocessing debug data collection
