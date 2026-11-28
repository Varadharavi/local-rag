# 02: Tests for `.ragignore` auto-creation

**What to build:** Test coverage for the `.ragignore` auto-creation behavior: file creation with defaults on first run, no-overwrite of an existing file, default patterns respected so noise directories are skipped, info message on stderr, and the ability to remove a default to re-enable indexing.

**Blocked by:** 01: Auto-create `.ragignore` with defaults on first run.

**Status:** resolved

- [ ] Test: missing `.ragignore` results in one created with default patterns
- [ ] Test: existing `.ragignore` is not overwritten
- [ ] Test: directories matching defaults are skipped on the first scan
- [ ] Test: info message appears on stderr when file is created; no message when it already exists
- [ ] Test: user removes a default from `.ragignore` and that directory is no longer ignored
