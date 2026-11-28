# RAG Service — Generic Per-Project Ingestion (Implementation Plan)

This document records the shared design for making the existing `~/services/rag/` RAG service generic: any project can point it at its own folder, which ingests into that project's own Chroma DB, updating only new/modified chunks and skipping already-processed files.

---

## Confirmed Design Decisions

| Decision | Chosen Option | Rationale |
|----------|---------------|-----------|
| **Invocation** | CLI command `rag-ingest <project-folder>` | Self-contained; no per-project code required |
| **Packaging** | pip entry-point from `~/services/rag/` | One command, system-wide, maintained in one place |
| **DB location** | `<project>/.rag/chroma/` | Each project owns its own Chroma DB; portable with the project |
| **Registry** | `<project>/.rag/registry.json` | `{path: sha256}` map of processed files; skip unchanged files |
| **File scope** | Configured extensions (`.md .txt .py .json .html` default) + `.ragignore` | Ingest text/code; skip binaries and noise |
| **Change detection** | SHA-256 content hash | Accurate; immune to `touch`/copies that reset mtime |
| **Chunking** | Recursive character split (default 1000 chars / 200 overlap) | Respects semantic boundaries; bounds chunk size |
| **Embedding model** | Configurable via `.rag/config.yaml`, default `embeddinggemma` | Not locked into one model |
| **Collection name** | Fixed `documents` per project | No cross-project collision since DBs are isolated |
| **Deleted files** | Yes — orphan chunks removed when source file disappears | Keeps DB accurate to folder |
| **Config file** | `.rag/config.yaml` (optional) | Per-project overrides for model, chunking, extensions |

---

## Per-Project Layout

```
<consumer-project>/
  .rag/
    config.yaml        # optional overrides
    registry.json      # {relative_path: sha256_hex}
    chroma/            # ChromaDB persistent storage
```

## CLI Usage

```
rag-ingest /path/to/project
```

Behavior on each run:

1. Scan `<project>` for files matching configured extensions, honoring `.ragignore`
2. For each candidate file: compute SHA-256; compare to `registry.json`
3. Skip files whose hash matches (already ingested and unchanged)
4. For new/changed files:
   - Read file text
   - Recursive character split into chunks (respect paragraphs/headings → sentences → characters)
   - Embed each chunk via Ollama (configured model, default `embeddinggemma`)
   - Upsert chunks into Chroma collection `documents` (ids keyed by `path#chunk-index`)
5. Write updated `registry.json`
6. Delete Chroma chunks for files in `registry.json` that no longer exist on disk (orphan cleanup)

## Config File (`.rag/config.yaml`)

```yaml
embedding_model: embeddinggemma   # Ollama embedding model
chunk_size: 1000                  # max chars per chunk
chunk_overlap: 200                # overlap between chunks
extensions:                       # file extensions to ingest
  - .md
  - .txt
  - .py
  - .json
  - .html
```

All keys optional; defaults applied when absent.

## Chroma Client

- `chromadb.PersistentClient(path=<project>/.rag/chroma/)` — one isolated Chroma DB per project
- Collection name: `documents`, metadata `{"hnsw:space": "cosine"}` (safe because each project has its own client/path)
- Persistence: handled by Chroma's embedded PersistentClient; no central server required
- `rag.py` (single-project demo) and `docker-compose.yml` (central Chroma server) removed — not needed for the generic per-project tool

## Extending `~/services/rag/`

The generic ingestion logic should live in `~/services/rag/` (e.g. a new `ingest.py` or `cli.py`) and be exposed as the `rag-ingest` console script via `pyproject.toml`/`setup.py` so it can be `pip install -e` once and used against any project folder.

The existing `rag.py` example remains as a reference; the new CLI is the supported generic path.

---

## Next Steps (Implementation)

1. Add ingestion + CLI module to `~/services/rag/`
2. Add `pyproject.toml` with `rag-ingest` entry point
3. `pip install -e ~/services/rag` to make `rag-ingest` available
4. Test against a consumer project (e.g. `teach/` or `orion-ai/`)
