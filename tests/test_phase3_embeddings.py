"""Phase 3 tests: FastEmbed ONNX embeddings and persistent ChromaDB in data/chroma."""

import json

from src.vector_store import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_CHROMA_DIR,
    embed_and_store_chunks,
    get_chroma_collection,
    query_collection,
)


def test_chroma_persisted_in_data_folder_with_3000_vectors():
    assert DEFAULT_CHROMA_DIR.is_dir()
    assert (DEFAULT_CHROMA_DIR / "chroma.sqlite3").is_file()

    col = get_chroma_collection(DEFAULT_CHROMA_DIR)
    assert col.count() == 3000

    sample = col.get(ids=["m_1726"], include=["embeddings", "metadatas", "documents"])
    assert len(sample["ids"]) == 1
    assert len(sample["embeddings"][0]) == 384
    assert sample["metadatas"][0]["title"] == "Iron Man"
    assert sample["metadatas"][0]["language"] == "English"


def test_similarity_query_with_metadata_filter():
    res = query_collection(
        "light feel good movie about friendship",
        n_results=5,
        where={"$and": [{"language": "Hindi"}, {"type": "Movie"}]},
    )
    ids = res["ids"][0]
    metas = res["metadatas"][0]
    assert 1 <= len(ids) <= 5
    for m in metas:
        assert m["language"] == "Hindi"
        assert m["type"] == "Movie"


def test_upsert_idempotency_on_temp_chroma(tmp_path):
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))[:5]
    mini_chunks = tmp_path / "mini_chunks.json"
    mini_chunks.write_text(json.dumps(chunks), encoding="utf-8")
    temp_chroma = tmp_path / "chroma"

    first = embed_and_store_chunks(chunks_path=mini_chunks, chroma_dir=temp_chroma, batch_size=5)
    second = embed_and_store_chunks(chunks_path=mini_chunks, chroma_dir=temp_chroma, batch_size=5)
    assert first["count"] == 5
    assert second["count"] == 5
