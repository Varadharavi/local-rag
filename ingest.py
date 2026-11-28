"""Generic per-project RAG ingestion.

Ingests text files from a project folder into that project's own Chroma DB,
updating only new or modified chunks and skipping already-processed files.

Usage:
    python -m ingest /path/to/project
    rag-ingest /path/to/project   (after pip install -e .)
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import chromadb
import ollama
import yaml

COLLECTION_NAME = "documents"

RAG_DIR = ".rag"
REGISTRY_FILE = "registry.json"
CONFIG_FILE = "config.yaml"
CHROMA_DIR = "chroma"

DEFAULT_EMBEDDING_MODEL = "embeddinggemma"
DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 200
DEFAULT_EXTENSIONS = (".md", ".markdown", ".txt", ".py", ".json", ".html")

DEFAULT_IGNORE_PATTERNS = (
    ".git",
    ".rag",
    "venv",
    ".venv",
    "node_modules",
    "__pycache__",
    "*.pyc",
    "*.pyo",
    "*.egg-info",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "chroma",
)


@dataclass(frozen=True)
class Config:
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    chunk_size: int = DEFAULT_CHUNK_SIZE
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS

    @classmethod
    def load(cls, rag_dir: Path) -> "Config":
        path = rag_dir / CONFIG_FILE
        if not path.exists():
            return cls()
        try:
            with path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError) as exc:
            print(f"warning: could not read {path}: {exc}; using defaults", file=sys.stderr)
            return cls()
        raw_extensions = data.get("extensions", DEFAULT_EXTENSIONS)
        extensions = tuple(
            ext if ext.startswith(".") else f".{ext}"
            for ext in raw_extensions
        )
        return cls(
            embedding_model=str(data.get("embedding_model", DEFAULT_EMBEDDING_MODEL)),
            chunk_size=int(data.get("chunk_size", DEFAULT_CHUNK_SIZE)),
            chunk_overlap=int(data.get("chunk_overlap", DEFAULT_CHUNK_OVERLAP)),
            extensions=extensions,
        )


def load_registry(rag_dir: Path) -> dict[str, str]:
    path = rag_dir / REGISTRY_FILE
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        print(f"warning: could not read registry {path}: {exc}; starting fresh", file=sys.stderr)
        return {}


def save_registry(rag_dir: Path, registry: dict[str, str]) -> None:
    rag_dir.mkdir(parents=True, exist_ok=True)
    with (rag_dir / REGISTRY_FILE).open("w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, sort_keys=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def load_ignore_patterns(rag_dir: Path) -> list[str]:
    ignore_file = rag_dir / ".ragignore"
    if not ignore_file.exists():
        return []
    patterns: list[str] = []
    try:
        with ignore_file.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    patterns.append(line)
    except OSError as exc:
        print(f"warning: could not read {ignore_file}: {exc}", file=sys.stderr)
    return patterns


def _matches_any(path: Path, patterns: Sequence[str]) -> bool:
    for pat in patterns:
        if path.match(pat):
            return True
        if fnmatch.fnmatch(str(path), pat):
            return True
        for part in path.parts:
            if fnmatch.fnmatch(part, pat):
                return True
    return False


def is_ignored(path: Path, project_root: Path, patterns: Sequence[str]) -> bool:
    try:
        rel = path.relative_to(project_root)
    except ValueError:
        return True
    return _matches_any(path, patterns) or _matches_any(rel, patterns)


def scan_files(project_root: Path, config: Config, ignore_patterns: Sequence[str]) -> list[Path]:
    extensions = {ext.lower() for ext in config.extensions}
    files: list[Path] = []
    for root, dirs, filenames in os.walk(project_root):
        root_path = Path(root)
        # Never ingest the project's own .rag metadata directory.
        if RAG_DIR in root_path.relative_to(project_root).parts:
            dirs.clear()
            continue
        if is_ignored(root_path, project_root, ignore_patterns):
            dirs.clear()
            continue
        dirs[:] = sorted(
            d for d in dirs
            if not is_ignored(root_path / d, project_root, ignore_patterns)
        )
        for name in sorted(filenames):
            p = root_path / name
            if p.suffix.lower() not in extensions:
                continue
            if is_ignored(p, project_root, ignore_patterns):
                continue
            files.append(p)
    return files


def split_into_chunks(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text into chunks of ~chunk_size, respecting semantic boundaries."""
    if not text or not text.strip():
        return []
    if len(text) <= chunk_size:
        return [text]
    separators = ["\n\n", "\n", ". ", " ", ""]
    raw = _split_recursive(text, separators, chunk_size)
    if overlap <= 0:
        return [c for c in raw if c.strip()]
    overlapped: list[str] = []
    for i, chunk in enumerate(raw):
        if i == 0:
            overlapped.append(chunk)
        else:
            overlapped.append(raw[i - 1][-overlap:] + chunk)
    return [c for c in overlapped if c.strip()]


def _split_recursive(text: str, separators: list[str], chunk_size: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    if not separators:
        return _split_chars(text, chunk_size)
    sep = separators[0]
    parts = text.split(sep)
    if len(parts) <= 1:
        return _split_recursive(text, separators[1:], chunk_size)
    chunks: list[str] = []
    buf = ""
    for part in parts:
        piece = part + sep
        if len(buf) + len(piece) <= chunk_size:
            buf += piece
        else:
            if buf:
                chunks.append(buf)
            buf = piece
            if len(buf) > chunk_size:
                sub = _split_recursive(buf, separators[1:], chunk_size)
                chunks.extend(sub[:-1])
                buf = sub[-1] if sub else ""
    if buf:
        chunks.append(buf)
    return [c for c in chunks if c.strip()]


def _split_chars(text: str, chunk_size: int) -> list[str]:
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


def embed_texts(texts: Sequence[str], model: str) -> list[list[float]]:
    response = ollama.embed(model=model, input=list(texts))
    return [list(e) for e in response.embeddings]


def ingest_project(project_folder: str | Path, verbose: bool = False) -> dict[str, int]:
    project_root = Path(project_folder).resolve()
    if not project_root.is_dir():
        raise NotADirectoryError(f"Not a directory: {project_root}")

    rag_dir = project_root / RAG_DIR
    chroma_dir = rag_dir / CHROMA_DIR
    rag_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)

    ignore_file = rag_dir / ".ragignore"
    if not ignore_file.exists():
        ignore_file.write_text("\n".join(DEFAULT_IGNORE_PATTERNS) + "\n", encoding="utf-8")
        print(f"info: created {ignore_file} with default ignore patterns", file=sys.stderr)

    config = Config.load(rag_dir)
    ignore_patterns = load_ignore_patterns(rag_dir)

    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    registry = load_registry(rag_dir)
    files = scan_files(project_root, config, ignore_patterns)

    stats = {"added": 0, "updated": 0, "skipped": 0, "deleted": 0}
    current_paths: set[str] = set()

    def vprint(msg: str) -> None:
        if verbose:
            print(msg, file=sys.stderr)

    for path in files:
        rel = str(path.relative_to(project_root))
        current_paths.add(rel)
        digest = sha256_file(path)
        if registry.get(rel) == digest:
            stats["skipped"] += 1
            vprint(f"{rel}: skipped (unchanged)")
            continue
        was_present = rel in registry
        # Remove stale chunks for this path before re-ingesting (chunk count may change).
        collection.delete(where={"path": rel})
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"warning: could not read {path}: {exc}; skipping", file=sys.stderr)
            continue
        chunks = split_into_chunks(text, config.chunk_size, config.chunk_overlap)
        if not chunks:
            registry[rel] = digest
            stats["skipped"] += 1
            vprint(f"{rel}: skipped (no chunks)")
            continue
        status = "updated" if was_present else "added"
        vprint(f"{rel}: {status} ({len(chunks)} chunks)")
        embeddings = embed_texts(chunks, config.embedding_model)
        ids = [f"{rel}#{i}" for i in range(len(chunks))]
        metadatas = [{"path": rel, "chunk_index": i} for i in range(len(chunks))]
        collection.upsert(ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas)
        for i in range(len(chunks)):
            vprint(f"  {rel}#{i}: upserted")
        registry[rel] = digest
        stats[status] += 1

    # Remove chunks for files that no longer exist on disk.
    for rel in list(registry.keys()):
        if rel not in current_paths:
            collection.delete(where={"path": rel})
            del registry[rel]
            stats["deleted"] += 1
            vprint(f"{rel}: removed (source deleted)")

    save_registry(rag_dir, registry)
    return stats


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ingest a project folder into its own per-project Chroma RAG DB.",
    )
    parser.add_argument(
        "project_folder",
        help="Path to the project folder to ingest.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print per-file and per-chunk progress to stderr.",
    )
    args = parser.parse_args(argv)

    try:
        stats = ingest_project(args.project_folder, verbose=args.verbose)
    except Exception as exc:  # surface any failure cleanly to the CLI user
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        "RAG ingestion complete: "
        f"{stats['added']} added, {stats['updated']} updated, "
        f"{stats['skipped']} skipped, {stats['deleted']} removed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
