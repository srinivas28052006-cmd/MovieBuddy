"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import openpyxl

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_XLSX_PATH = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "data" / "processed"


def _clean_str(value: Any) -> str | None:
    """Return stripped string or None if empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _to_bool(value: Any) -> bool:
    """Convert 0/1, '0'/'1', or boolean values to Python bool."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return int(value) != 0
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def _to_int(value: Any) -> int | None:
    """Convert numeric values (including '2008.0') to int or None."""
    if value is None or str(value).strip() == "":
        return None
    return int(round(float(value)))


def _to_float(value: Any) -> float | None:
    """Convert numeric values to float or None."""
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def normalize_certification(value: Any) -> str:
    """Normalize India certification; empty becomes 'Unknown' (never safe/unsafe)."""
    text = _clean_str(value)
    if not text:
        return "Unknown"
    if text == "U/A":
        return "UA"
    return text


def _read_sheet_dicts(ws: openpyxl.worksheet.worksheet.Worksheet) -> list[dict[str, Any]]:
    """Read an openpyxl worksheet into a list of dicts, skipping empty trailing rows."""
    rows_iter = ws.iter_rows(values_only=True)
    try:
        raw_headers = next(rows_iter)
    except StopIteration:
        return []

    headers = [str(h).strip() if h is not None else "" for h in raw_headers]
    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        record = {
            headers[i]: (row[i] if i < len(row) else None)
            for i in range(len(headers))
            if headers[i]
        }
        records.append(record)
    return records


def clean_title_row(row: dict[str, Any]) -> dict[str, Any]:
    """Clean and type-normalize a single row from the Titles sheet."""
    return {
        "title_id": _clean_str(row.get("title_id")),
        "type": _clean_str(row.get("type")),
        "title": _clean_str(row.get("title")),
        "original_title": _clean_str(row.get("original_title")),
        "language": _clean_str(row.get("language")),
        "industry": _clean_str(row.get("industry")),
        "origin_country": _clean_str(row.get("origin_country")),
        "release_year": _to_int(row.get("release_year")),
        "era": _clean_str(row.get("era")),
        "runtime_min": _to_int(row.get("runtime_min")),
        "length_bucket": _clean_str(row.get("length_bucket")),
        "seasons": _to_int(row.get("seasons")),
        "episodes": _to_int(row.get("episodes")),
        "binge_hours": _to_float(row.get("binge_hours")),
        "status": _clean_str(row.get("status")),
        "certification_in": normalize_certification(row.get("certification_in")),
        "genres": _clean_str(row.get("genres")),
        "keywords": _clean_str(row.get("keywords")),
        "mood": _clean_str(row.get("mood")),
        "themes": _clean_str(row.get("themes")),
        "intensity": _clean_str(row.get("intensity")),
        "watch_with": _clean_str(row.get("watch_with")),
        "content_notes": _clean_str(row.get("content_notes")),
        "hook": _clean_str(row.get("hook")),
        "overview": _clean_str(row.get("overview")),
        "director_or_creator": _clean_str(row.get("director_or_creator")),
        "top_cast": _clean_str(row.get("top_cast")),
        "rating": _to_float(row.get("rating")),
        "vote_count": _to_int(row.get("vote_count")),
        "popularity": _to_float(row.get("popularity")),
        "streaming_in": _clean_str(row.get("streaming_in")),
        "free_to_watch": _to_bool(row.get("free_to_watch")),
        "watch_page_url": _clean_str(row.get("watch_page_url")),
        "poster_url": _clean_str(row.get("poster_url")),
        "tmdb_url": _clean_str(row.get("tmdb_url")),
        "imdb_url": _clean_str(row.get("imdb_url")),
        "has_plot": _to_bool(row.get("has_plot")),
        "search_text": _clean_str(row.get("search_text")),
        "data_as_of": _clean_str(row.get("data_as_of")),
    }


def clean_where_to_watch_row(row: dict[str, Any]) -> dict[str, Any] | None:
    """Clean a single row from Where to watch; returns None if region != 'IN'."""
    region = _clean_str(row.get("region"))
    if region != "IN":
        return None
    platform = _clean_str(row.get("platform"))
    platform_group = _clean_str(row.get("platform_group")) or platform
    return {
        "title_id": _clean_str(row.get("title_id")),
        "title": _clean_str(row.get("title")),
        "platform": platform,
        "platform_group": platform_group,
        "access_type": _clean_str(row.get("access_type")),
        "region": region,
        "as_of": _clean_str(row.get("as_of")),
    }


def load_and_clean_workbook(
    xlsx_path: Path = DEFAULT_XLSX_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Load all 4 sheets, clean per data dictionary, join on title_id, and save to data/processed."""
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        raw_titles = _read_sheet_dicts(wb["Titles"])
        raw_watch = _read_sheet_dicts(wb["Where to watch"])
        raw_dict = _read_sheet_dicts(wb["Data dictionary"])
        raw_sources = _read_sheet_dicts(wb["Sources and credits"])
    finally:
        wb.close()

    titles_clean = [clean_title_row(r) for r in raw_titles if _clean_str(r.get("title_id"))]

    watch_clean: list[dict[str, Any]] = []
    watch_by_id: dict[str, list[dict[str, Any]]] = {}
    for r in raw_watch:
        cleaned = clean_where_to_watch_row(r)
        if cleaned and cleaned["title_id"]:
            watch_clean.append(cleaned)
            watch_by_id.setdefault(cleaned["title_id"], []).append(
                {
                    "platform_group": cleaned["platform_group"],
                    "access_type": cleaned["access_type"],
                    "region": cleaned["region"],
                    "as_of": cleaned["as_of"],
                }
            )

    titles_joined: list[dict[str, Any]] = []
    for t in titles_clean:
        options = watch_by_id.get(t["title_id"], [])
        platform_groups = sorted(
            {opt["platform_group"] for opt in options if opt.get("platform_group")}
        )
        titles_joined.append(
            {
                **t,
                "where_to_watch": options,
                "platform_groups": platform_groups,
            }
        )

    data_dictionary = [
        {k: _clean_str(v) for k, v in r.items()} for r in raw_dict
    ]
    sources_and_credits = [
        {k: _clean_str(v) for k, v in r.items()} for r in raw_sources
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "titles_clean.json": titles_clean,
        "where_to_watch_clean.json": watch_clean,
        "titles_joined.json": titles_joined,
        "data_dictionary.json": data_dictionary,
        "sources_and_credits.json": sources_and_credits,
    }
    for filename, payload in outputs.items():
        (output_dir / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "counts": {
            "titles": len(titles_clean),
            "where_to_watch": len(watch_clean),
            "titles_joined": len(titles_joined),
            "data_dictionary": len(data_dictionary),
            "sources_and_credits": len(sources_and_credits),
        },
        "output_dir": str(output_dir),
        "titles_joined": titles_joined,
        "where_to_watch_clean": watch_clean,
        "data_dictionary": data_dictionary,
        "sources_and_credits": sources_and_credits,
    }
