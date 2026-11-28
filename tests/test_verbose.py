"""Tests for verbose output in rag-ingest.

TDD: these tests define the verbose behavior before implementation.
Run: /mnt/ssd/services/rag/venv/bin/python -m unittest tests/test_verbose.py -v
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

import ingest


def make_project(root: Path) -> Path:
    """Create a minimal project with a .rag dir and a couple of small files."""
    project = root / "proj"
    (project / ".rag").mkdir(parents=True)
    # Pre-create .ragignore so the auto-create feature doesn't print to stderr
    # during verbose-output tests.
    (project / ".rag" / ".ragignore").write_text("", encoding="utf-8")
    (project / "a.md").write_text(
        "alpha beta gamma delta epsilon zeta eta theta"
    )
    (project / "b.txt").write_text(
        "one two three four five six seven eight nine ten"
    )
    return project


EMBED = MagicMock(embeddings=[[0.1, 0.2]])


class TestVerboseDefaultQuiet(unittest.TestCase):
    """Default (no verbose) must be silent on stderr."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_default_quiet_no_stderr(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stderr = io.StringIO()
                with patch("sys.stderr", stderr):
                    stats = ingest.ingest_project(project, verbose=False)
        self.assertEqual(stderr.getvalue(), "")
        self.assertIn("added", stats)


class TestVerboseFileLevel(unittest.TestCase):
    """Verbose mode logs one line per candidate file."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_verbose_added_and_updated(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stderr = io.StringIO()
                with patch("sys.stderr", stderr):
                    stats1 = ingest.ingest_project(project, verbose=True)
                out1 = stderr.getvalue()
            # Each small file is < chunk_size, so 1 chunk each.
            self.assertIn("a.md: added (1 chunks)", out1)
            self.assertIn("b.txt: added (1 chunks)", out1)
            self.assertEqual(stats1["added"], 2)

            # Second run: both unchanged -> skipped (temp dir still alive)
            stderr2 = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client2:
                coll2 = MagicMock()
                mock_client2.return_value.get_or_create_collection.return_value = coll2
                with patch("sys.stderr", stderr2):
                    stats2 = ingest.ingest_project(project, verbose=True)
            out2 = stderr2.getvalue()
        self.assertIn("a.md: skipped (unchanged)", out2)
        self.assertIn("b.txt: skipped (unchanged)", out2)
        self.assertEqual(stats2["skipped"], 2)

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_verbose_changed_file(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stderr = io.StringIO()
                with patch("sys.stderr", stderr):
                    ingest.ingest_project(project, verbose=True)
                first = stderr.getvalue()
            # Modify a.md -> should be updated on next run
            (project / "a.md").write_text(
                "completely different content now here"
            )
            stderr2 = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client2:
                coll2 = MagicMock()
                mock_client2.return_value.get_or_create_collection.return_value = coll2
                with patch("sys.stderr", stderr2):
                    stats = ingest.ingest_project(project, verbose=True)
            out2 = stderr2.getvalue()
        self.assertIn("a.md: updated (1 chunks)", out2)


class TestVerbosePerChunk(unittest.TestCase):
    """Verbose mode logs each chunk as upserted."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_verbose_per_chunk_upserted(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stderr = io.StringIO()
                with patch("sys.stderr", stderr):
                    ingest.ingest_project(project, verbose=True)
        out = stderr.getvalue()
        self.assertIn("  a.md#0: upserted", out)
        self.assertIn("  b.txt#0: upserted", out)


class TestVerboseOrphanCleanup(unittest.TestCase):
    """Verbose mode logs orphan removal for deleted files."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_verbose_orphan_removed(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            # Pre-populate registry with a file that no longer exists
            registry = {"a.md": "abc123", "ghost.md": "deadbeef"}
            (project / ".rag" / "registry.json").write_text(json.dumps(registry))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stderr = io.StringIO()
                with patch("sys.stderr", stderr):
                    ingest.ingest_project(project, verbose=True)
        out = stderr.getvalue()
        self.assertIn("ghost.md: removed (source deleted)", out)


class TestStdoutSummaryUnchanged(unittest.TestCase):
    """The stdout summary line must still appear regardless of verbose."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_summary_on_stdout(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                stdout = io.StringIO()
                with patch("sys.stdout", stdout):
                    with patch.object(sys, "argv", ["rag-ingest", str(project)]):
                        ingest.main()
        out = stdout.getvalue()
        self.assertIn("RAG ingestion complete:", out)


if __name__ == "__main__":
    unittest.main()
