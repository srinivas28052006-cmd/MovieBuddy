"""Phase 1 tests: Data loading, cleaning per data dictionary, and joining."""

import json
from pathlib import Path

from src.data_loader import (
    DEFAULT_OUTPUT_DIR,
    clean_title_row,
    clean_where_to_watch_row,
    load_and_clean_workbook,
    normalize_certification,
)

ROOT = Path(__file__).resolve().parent.parent


def test_normalize_certification():
    assert normalize_certification(None) == "Unknown"
    assert normalize_certification("") == "Unknown"
    assert normalize_certification("   ") == "Unknown"
    assert normalize_certification("UA ") == "UA"
    assert normalize_certification("U/A") == "UA"
    assert normalize_certification("U/A 13+") == "U/A 13+"


def test_clean_title_row_types():
    cleaned = clean_title_row(
        {
            "title_id": "m_1",
            "type": "Movie",
            "title": "Test",
            "release_year": "2020.0",
            "runtime_min": "115.0",
            "certification_in": None,
            "free_to_watch": "1",
            "has_plot": "0",
            "rating": "7.5",
        }
    )
    assert cleaned["release_year"] == 2020
    assert cleaned["runtime_min"] == 115
    assert cleaned["certification_in"] == "Unknown"
    assert cleaned["free_to_watch"] is True
    assert cleaned["has_plot"] is False
    assert cleaned["rating"] == 7.5


def test_clean_where_to_watch_filters_non_in():
    assert clean_where_to_watch_row({"region": "US", "title_id": "m_1"}) is None
    row = clean_where_to_watch_row(
        {
            "title_id": "m_1",
            "title": "Test",
            "platform": "VI movies and tv",
            "platform_group": "Vi Movies and TV",
            "access_type": "Subscription",
            "region": "IN",
            "as_of": "2026-11-21",
        }
    )
    assert row is not None
    assert row["platform_group"] == "Vi Movies and TV"


def test_full_workbook_ingest_and_processed_files():
    result = load_and_clean_workbook()
    assert result["counts"]["titles"] == 3000
    assert result["counts"]["where_to_watch"] == 8886
    assert result["counts"]["titles_joined"] == 3000
    assert result["counts"]["data_dictionary"] == 46
    assert result["counts"]["sources_and_credits"] == 5

    for fname in (
        "titles_clean.json",
        "where_to_watch_clean.json",
        "titles_joined.json",
        "data_dictionary.json",
        "sources_and_credits.json",
    ):
        fpath = DEFAULT_OUTPUT_DIR / fname
        assert fpath.is_file(), f"Missing output file: {fpath}"

    joined = json.loads((DEFAULT_OUTPUT_DIR / "titles_joined.json").read_text(encoding="utf-8"))
    assert len(joined) == 3000
    assert all(t["certification_in"] != "" and t["certification_in"] is not None for t in joined)
    assert all(isinstance(t["free_to_watch"], bool) for t in joined)
    assert all(isinstance(t["has_plot"], bool) for t in joined)
