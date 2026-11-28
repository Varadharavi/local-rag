# Spec: Auto-create `.ragignore` with defaults on first run

## Problem Statement

When a user runs `rag-ingest <project-folder>` for the first time, the `.ragignore` file does not yet exist (it lives inside `<project>/.rag/`, which is only created during ingestion). As a result, the first run scans and indexes everything — including noise directories like `venv/`, `node_modules/`, `.git/`, `__pycache__/`, etc. — before the user has any chance to exclude them.

## Solution

On the first run of `rag-ingest`, if `<project>/.rag/.ragignore` does not exist, create it with a sensible set of default ignore patterns before scanning begins. On subsequent runs, the existing `.ragignore` is respected and never overwritten. The user can edit the generated file to remove any defaults they want indexed. This ensures the very first ingestion skips common noise without requiring hard-coded patterns in the scan logic.

## User Stories

1. As a developer, I want `rag-ingest` to create a `.ragignore` file automatically on first run so that common noise directories are ignored without me having to create the file manually.
2. As a developer, I want the default `.ragignore` to exclude common dependency and cache directories (e.g., `venv`, `node_modules`, `__pycache__`) so that my first ingestion does not waste time and storage on irrelevant files.
3. As a developer, I want `.ragignore` to be created before any files are scanned so that the first run is safe and no noise is accidentally indexed.
4. As a developer, I want `rag-ingest` to never overwrite an existing `.ragignore` so that my custom ignore patterns are preserved across runs.
5. As a developer, I want to be able to remove lines from the generated `.ragignore` so that I can opt into indexing directories that are ignored by default (e.g., keep `venv` if I need it indexed).
6. As a developer, I want `rag-ingest` to print an informational message when it creates `.ragignore` so that I am aware the file was generated.
7. As a developer, I want the informational message to go to stderr so that it does not pollute stdout (which may be piped to other tools).
8. As a developer, I want existing projects that already have a `.ragignore` to continue working exactly as before, with no behavior change.
9. As a developer, I want `.ragignore` to live inside `<project>/.rag/` so that ignore configuration stays scoped to the project alongside `config.yaml` and `registry.json`.
10. As a developer, I want the default ignore patterns to be user-editable text in `.ragignore` rather than hard-coded in the tool so that I have full control over what is excluded.

## Implementation Decisions

- Module modified: the ingestion module (`ingest.py`).
- `ingest_project()` gains an internal step that creates `.ragignore` with defaults when absent; no change to its public signature or return type.
- Default patterns are written as plain text in `.ragignore` (e.g., `.git`, `.rag`, `venv`, `.venv`, `node_modules`, `__pycache__`, `*.pyc`, `*.egg-info`, `.mypy_cache`, `.pytest_cache`, `.idea`, `.vscode`, `chroma`).
- Creation timing: after `rag_dir` exists but before `load_ignore_patterns()` and `scan_files()`, so the first scan already respects the defaults.
- No overwrite: if `.ragignore` already exists, it is left untouched.
- Output: informational message printed to stderr when the file is created; stdout unchanged.
- No new dependencies: standard library only.
- No CLI flag: creation happens automatically; the user can edit or delete the file after creation.

## Testing Decisions

- Good tests assert external behavior only: a missing `.ragignore` results in one being created with default patterns, an existing `.ragignore` is not overwritten, directories matching defaults are skipped on the first scan, and the info message appears on stderr.
- Module tested: the ingestion module (`ingest_project` and `main`).
- Prior art: existing verbose-output tests in `tests/test_verbose.py` use `tempfile.TemporaryDirectory`, `unittest.mock.patch` for `chromadb.PersistentClient` and `ollama.embed`, and capture `sys.stderr`/`sys.stdout`. New tests follow the same seam and style.
- Test cases:
  1. First run with no `.ragignore`: file is created, defaults present, noise directories skipped.
  2. Run with existing `.ragignore`: file contents unchanged after run.
  3. User removes a default from `.ragignore`: that directory is no longer ignored.
  4. Info message appears on stderr when file is created; no message when file already exists.

## Out of Scope

- Negation patterns (e.g., `!venv` to re-include an ignored directory).
- A global/fallback `.ragignore` outside the project.
- CLI flags to disable or customize default generation.
- Moving `.ragignore` to the project root or script directory.
- Changing the scan/match logic in `_matches_any` or `is_ignored`.

## Further Notes

- The default patterns are written as plain text in `.ragignore`; the existing pattern-matching logic (`fnmatch` against path parts and relative paths) applies unchanged.
- The `chroma/` directory inside `.rag/` should be ignored to prevent re-ingesting the vector store itself.
- After implementation, update `IMPLEMENTATION_PLAN.md` to reflect this behavior.
