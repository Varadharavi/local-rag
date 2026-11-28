"""Tests for `.ragignore` auto-creation with defaults on first run.

Run: /mnt/ssd/services/rag/venv/bin/python -m unittest tests/test_ragignore.py -v
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

import ingest


EMBED = MagicMock(embeddings=[[0.1, 0.2]])


def make_project(root: Path, with_ragignore: bool = False) -> Path:
    """Create a minimal project with a .rag dir, optional .ragignore, and files."""
    project = root / "proj"
    (project / ".rag").mkdir(parents=True)
    if with_ragignore:
        (project / ".rag" / ".ragignore").write_text("*.log\n", encoding="utf-8")
    (project / "a.md").write_text("alpha beta gamma delta epsilon zeta eta theta")
    # Noise files that defaults should ignore
    (project / "venv" / "lib" / "site-packages" / "x.py").parents[0].mkdir(parents=True, exist_ok=True)
    (project / "venv" / "lib" / "site-packages" / "x.py").write_text("noise")
    (project / "node_modules" / "pkg" / "index.js").parents[0].mkdir(parents=True, exist_ok=True)
    (project / "node_modules" / "pkg" / "index.js").write_text("noise")
    return project


class TestRagignoreAutoCreation(unittest.TestCase):
    """`.ragignore` is created with defaults on first run, never overwritten."""

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_first_run_creates_ragignore_with_defaults(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            ignore_file = project / ".rag" / ".ragignore"
            self.assertFalse(ignore_file.exists())

            stderr = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                with patch("sys.stderr", stderr):
                    ingest.ingest_project(project, verbose=False)

            self.assertTrue(ignore_file.exists(), ".ragignore was not created on first run")
            content = ignore_file.read_text()
            for pat in (".git", ".rag", "venv", "node_modules", "__pycache__", "chroma"):
                self.assertIn(pat, content, f"default pattern {pat!r} missing from .ragignore")
            self.assertIn("info: created", stderr.getvalue())

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_existing_ragignore_not_overwritten(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td), with_ragignore=True)
            ignore_file = project / ".rag" / ".ragignore"
            before = ignore_file.read_text()

            stderr = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                with patch("sys.stderr", stderr):
                    ingest.ingest_project(project, verbose=False)

            self.assertEqual(ignore_file.read_text(), before, "existing .ragignore was overwritten")
            self.assertNotIn("info: created", stderr.getvalue())

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_noise_dirs_skipped_on_first_scan(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))

            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                ingest.ingest_project(project, verbose=False)

            # Only a.md should be ingested; venv and node_modules files skipped
            upsert_call = coll.upsert.call_args
            self.assertIsNotNone(upsert_call)
            ids = upsert_call.kwargs["ids"]
            self.assertTrue(any("a.md" in i for i in ids), f"a.md not upserted: {ids}")
            self.assertFalse(
                any("venv" in i or "node_modules" in i for i in ids),
                f"noise dirs were not skipped: {ids}",
            )

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_info_message_only_on_creation(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            # First run: creates file + info message
            project = make_project(Path(td))
            stderr1 = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                with patch("sys.stderr", stderr1):
                    ingest.ingest_project(project, verbose=False)
            self.assertIn("info: created", stderr1.getvalue())

            # Second run: file exists, no info message
            stderr2 = io.StringIO()
            with patch("ingest.chromadb.PersistentClient") as mock_client2:
                coll2 = MagicMock()
                mock_client2.return_value.get_or_create_collection.return_value = coll2
                with patch("sys.stderr", stderr2):
                    ingest.ingest_project(project, verbose=False)
            self.assertNotIn("info: created", stderr2.getvalue())

    @patch("ingest.ollama.embed", return_value=EMBED)
    def test_removed_default_no_longer_ignored(self, mock_embed):
        with tempfile.TemporaryDirectory() as td:
            project = make_project(Path(td))
            ignore_file = project / ".rag" / ".ragignore"

            # First run creates defaults (venv ignored)
            with patch("ingest.chromadb.PersistentClient") as mock_client:
                coll = MagicMock()
                mock_client.return_value.get_or_create_collection.return_value = coll
                ingest.ingest_project(project, verbose=False)
            first_ids = coll.upsert.call_args.kwargs["ids"]
            self.assertFalse(any("venv" in i for i in first_ids))

            # User removes the `venv` default from .ragignore
            content = ignore_file.read_text().replace("venv\n", "")
            ignore_file.write_text(content, encoding="utf-8")

            # Second run: venv file is now scanned and ingested
            coll2 = MagicMock()
            with patch("ingest.chromadb.PersistentClient") as mock_client2:
                mock_client2.return_value.get_or_create_collection.return_value = coll2
                ingest.ingest_project(project, verbose=False)
            second_ids = coll2.upsert.call_args.kwargs["ids"]
            self.assertTrue(
                any("venv" in i for i in second_ids),
                f"venv still ignored after removing default: {second_ids}",
            )


if __name__ == "__main__":
    unittest.main()
