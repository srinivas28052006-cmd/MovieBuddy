"""Phase 3: FastEmbed (BAAI/bge-small-en-v1.5 ONNX) + persistent ChromaDB in data/chroma."""

from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "chunks.json"
DEFAULT_CHROMA_DIR = ROOT_DIR / "data" / "chroma"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"


@lru_cache(maxsize=1)
def get_embedding_model(model_name: str = EMBEDDING_MODEL_NAME) -> TextEmbedding:
    """Return a cached single-thread FastEmbed ONNX CPU model for low RAM usage."""
    return TextEmbedding(model_name=model_name, threads=1)


@lru_cache(maxsize=4)
def _get_cached_collection(chroma_dir_str: str, collection_name: str) -> chromadb.Collection:
    client = chromadb.PersistentClient(path=chroma_dir_str)
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> chromadb.Collection:
    """Open or create the persistent ChromaDB collection using cosine similarity."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    return _get_cached_collection(str(chroma_dir.resolve()), collection_name)


def embed_and_store_chunks(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    batch_size: int = 128,
) -> dict[str, Any]:
    """Embed all chunks with FastEmbed and upsert them into persistent ChromaDB."""
    t0 = time.perf_counter()
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir)

    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        ids = [c["id"] for c in batch]
        docs = [c["document"] for c in batch]
        metas = [c["metadata"] for c in batch]
        vectors = [vec.tolist() for vec in model.embed(docs, batch_size=batch_size)]
        collection.upsert(
            ids=ids,
            embeddings=vectors,
            documents=docs,
            metadatas=metas,
        )

    elapsed = time.perf_counter() - t0
    return {
        "count": collection.count(),
        "collection_name": COLLECTION_NAME,
        "chroma_dir": str(chroma_dir),
        "model": EMBEDDING_MODEL_NAME,
        "elapsed_sec": round(elapsed, 2),
    }


def query_collection(
    query_text: str,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
) -> dict[str, Any]:
    """Embed a query string and run similarity search against persistent ChromaDB."""
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir)
    query_vec = next(model.embed([query_text])).tolist()
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        kwargs["where"] = where
    return collection.query(**kwargs)
