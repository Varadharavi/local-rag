# Tickets: Verbose output for `rag-ingest`

## T-1: Add `--verbose` / `-v` CLI flag
Wire a boolean `--verbose` / `-v` flag through argparse into `ingest_project(project_folder, verbose=False)`. Default `False` preserves current quiet behavior. No output changes yet.

## T-2: File-level verbose logging
Log one stderr line per candidate file when `verbose=True`:
- `skipped (unchanged)`, `skipped (no chunks)`, `added (N chunks)`, `updated (N chunks)`.
Guard all prints with `verbose`.

## T-3: Per-chunk verbose logging
Log `  <rel path>#<i>: upserted` per chunk as it is embedded + upserted, only when `verbose=True` and work is being done.

## T-4: Orphan cleanup verbose logging
Log `<rel path>: removed (source deleted)` per registry entry whose file no longer exists on disk, only when `verbose=True`.

## T-5: Tests (TDD)
Add tests covering: default quiet (no stderr), verbose file-level lines, verbose per-chunk lines, verbose orphan lines, and that stdout summary is unchanged. Run before/after implementation.

## T-6: Code review + retro
Review diff against spec and decisions; run lint/type check; retro.