# Spec: Verbose output for `rag-ingest`

## Goal
Let the user see which chunks are completed vs pending during `rag-ingest <project-folder>`, with per-file status and per-chunk progress.

## CLI
- Add boolean flag `--verbose` / `-v` to `rag-ingest`.
- Default (no flag): quiet — only the existing one-line summary on stdout.
- With `--verbose`: progress detail on **stderr** (stdout stays clean for piping).

## Output (stderr, only when `--verbose`)
File level (one line per candidate file):
- `<rel path>: skipped (unchanged)` — hash matches registry, no work done.
- `<rel path>: skipped (no chunks)` — file read but produced zero chunks.
- `<rel path>: added (N chunks)` — new file, N chunks to embed+upsert.
- `<rel path>: updated (N chunks)` — changed file, N chunks to embed+upsert.
- `<rel path>: removed (source deleted)` — orphan cleanup, file no longer on disk.

Chunk level (one line per chunk, only when work is done):
- `  <rel path>#<i>: upserted` — chunk embedded and upserted to Chroma.

## Summary line (stdout, always)
Unchanged: `RAG ingestion complete: X added, Y updated, Z skipped, W removed.`

## Implementation
- `ingest_project(project_folder, verbose=False)` — `verbose` gates all stderr prints.
- `main()` parses `-v`/`--verbose` and forwards to `ingest_project`.
- Use plain `print(..., file=sys.stderr)`; no new dependencies.
- Default `verbose=False` preserves existing behavior.

## Non-goals (out of scope)
- Per-chunk "pending" lines (pending = not yet logged).
- `-vv` / countable verbosity levels.
- Logging file contents.
- Python `logging` module migration.