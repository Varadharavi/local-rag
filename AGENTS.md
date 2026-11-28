# RAG Service

Generic per-project RAG ingestion CLI (Ollama + ChromaDB). Any project ingests its own folder into its own `.rag/chroma/` DB via `rag-ingest <project-folder>`, updating only new/modified chunks and skipping unchanged files.

## Agent skills

### Issue tracker

GitHub issues in `Varadharavi/local-rag` (use `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five canonical labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout — `GLOSSARY.md` + `docs/adr/` at repo root. See `docs/agents/domain.md`.
