# 01: Auto-create `.ragignore` with defaults on first run

**What to build:** On the first `rag-ingest` run against a project, if `<project>/.rag/.ragignore` does not exist, create it with default ignore patterns before any files are scanned. An existing `.ragignore` is never overwritten. An informational message is printed to stderr when the file is created.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] First run creates `.ragignore` with default patterns before scanning begins
- [ ] Default patterns cover common noise (e.g. `.git`, `.rag`, `venv`, `node_modules`, `__pycache__`, `chroma`)
- [ ] Existing `.ragignore` is left untouched on subsequent runs
- [ ] Info message printed to stderr when file is created; stdout unchanged
