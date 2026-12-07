"""Phase 2 tests: Atomic entity-level chunking and ChromaDB metadata validity."""

import json

from src.chunker import (
    DEFAULT_CHUNKS_PATH,
    MAX_WORDS_SAFETY,
    build_chunks,
    build_document_text,
    build_metadata,
)


def test_build_document_text_enriches_and_falls_back():
    doc = build_document_text(
        {
            "title_id": "m_99",
            "title": "Sample",
            "release_year": 2022,
            "language": "Kannada",
            "type": "Movie",
            "genres": "Comedy",
            "hook": "A fun trip.",
            "mood": "Feel good",
            "themes": "Friendship",
            "intensity": "Light",
            "watch_with": "Friends",
            "director_or_creator": "Jane Doe",
            "top_cast": "Actor A",
        }
    )
    assert "Sample (2022)" in doc
    assert "Mood: Feel good." in doc
    assert "Themes: Friendship." in doc
    assert "Cast: Actor A." in doc


def test_build_metadata_has_no_none_or_lists():
    meta = build_metadata(
        {
            "title_id": "tv_1",
            "type": "Series",
            "title": "Show",
            "language": "Hindi",
            "certification_in": "Unknown",
            "free_to_watch": False,
            "has_plot": True,
            "runtime_min": None,
            "seasons": 2,
            "platform_groups": ["Netflix", "YouTube"],
        }
    )
    assert "runtime_min" not in meta
    assert meta["seasons"] == 2
    assert meta["platform_groups"] == "|Netflix|YouTube|"
    for v in meta.values():
        assert isinstance(v, (str, int, float, bool))


def test_full_chunking_output_and_limits():
    chunks = build_chunks()
    assert len(chunks) == 3000
    assert DEFAULT_CHUNKS_PATH.is_file()

    loaded = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    assert len(loaded) == 3000

    ids = {c["id"] for c in loaded}
    assert len(ids) == 3000

    for c in loaded:
        assert c["document"].strip()
        assert len(c["document"].split()) <= MAX_WORDS_SAFETY
        for v in c["metadata"].values():
            assert isinstance(v, (str, int, float, bool))
        assert "tmdb_url" in c["display"]
        assert "where_to_watch" in c["display"]
