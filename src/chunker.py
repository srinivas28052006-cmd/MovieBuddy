"""Phase 2: Entity-level chunking (1 atomic chunk per title_id) for Movie Buddy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_PATH = ROOT_DIR / "data" / "processed" / "titles_joined.json"
DEFAULT_CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "chunks.json"

MAX_WORDS_SAFETY = 400


def _build_fallback_search_text(title_rec: dict[str, Any]) -> str:
    """Construct base semantic text if search_text is ever missing."""
    parts = [
        f"{title_rec.get('title') or ''} ({title_rec.get('release_year') or ''}).",
        f"{title_rec.get('language') or ''} {title_rec.get('type') or ''}.",
    ]
    if title_rec.get("genres"):
        parts.append(f"Genres: {title_rec['genres']}.")
    if title_rec.get("keywords"):
        parts.append(f"Keywords: {title_rec['keywords']}.")
    if title_rec.get("hook"):
        parts.append(str(title_rec["hook"]))
    if title_rec.get("overview"):
        parts.append(str(title_rec["overview"]))
    return " ".join(p for p in parts if p).strip()


def build_document_text(title_rec: dict[str, Any]) -> str:
    """Build enriched atomic embedding text from search_text plus vibe/credit fields."""
    base = (title_rec.get("search_text") or "").strip()
    if not base:
        base = _build_fallback_search_text(title_rec)

    extras: list[str] = []
    for label, key in (
        ("Mood", "mood"),
        ("Themes", "themes"),
        ("Intensity", "intensity"),
        ("Watch with", "watch_with"),
        ("Director/Creator", "director_or_creator"),
        ("Cast", "top_cast"),
    ):
        val = title_rec.get(key)
        if val:
            extras.append(f"{label}: {val}.")

    combined = f"{base} {' '.join(extras)}".strip() if extras else base
    words = combined.split()
    if len(words) > MAX_WORDS_SAFETY:
        combined = " ".join(words[:MAX_WORDS_SAFETY])
    return combined


def _pipe_join(values: list[str] | str | None) -> str:
    """Join list or comma-separated string into '|a|b|' format for exact substring filters."""
    if not values:
        return ""
    if isinstance(values, str):
        items = [v.strip() for v in values.split(",") if v.strip()]
    else:
        items = [str(v).strip() for v in values if str(v).strip()]
    return f"|{'|'.join(items)}|" if items else ""


def build_metadata(title_rec: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Build flat ChromaDB-compatible metadata (str, int, float, bool; no None values)."""
    meta: dict[str, str | int | float | bool] = {
        "title_id": str(title_rec["title_id"]),
        "type": str(title_rec.get("type") or ""),
        "title": str(title_rec.get("title") or ""),
        "language": str(title_rec.get("language") or ""),
        "industry": str(title_rec.get("industry") or ""),
        "era": str(title_rec.get("era") or ""),
        "length_bucket": str(title_rec.get("length_bucket") or ""),
        "certification_in": str(title_rec.get("certification_in") or "Unknown"),
        "intensity": str(title_rec.get("intensity") or ""),
        "free_to_watch": bool(title_rec.get("free_to_watch", False)),
        "has_plot": bool(title_rec.get("has_plot", False)),
        "genres": _pipe_join(title_rec.get("genres")),
        "watch_with": _pipe_join(title_rec.get("watch_with")),
        "content_notes": _pipe_join(title_rec.get("content_notes")),
        "platform_groups": _pipe_join(title_rec.get("platform_groups")),
        "data_as_of": str(title_rec.get("data_as_of") or ""),
    }

    for int_key in ("release_year", "runtime_min", "seasons", "vote_count"):
        val = title_rec.get(int_key)
        if val is not None:
            meta[int_key] = int(val)

    for float_key in ("binge_hours", "rating", "popularity"):
        val = title_rec.get(float_key)
        if val is not None:
            meta[float_key] = float(val)

    return meta


def build_display_record(title_rec: dict[str, Any]) -> dict[str, Any]:
    """Extract deterministic display fields required by UI cards and guardrails."""
    return {
        "title_id": title_rec["title_id"],
        "type": title_rec.get("type"),
        "title": title_rec.get("title"),
        "original_title": title_rec.get("original_title"),
        "language": title_rec.get("language"),
        "industry": title_rec.get("industry"),
        "release_year": title_rec.get("release_year"),
        "era": title_rec.get("era"),
        "runtime_min": title_rec.get("runtime_min"),
        "seasons": title_rec.get("seasons"),
        "rating": title_rec.get("rating"),
        "certification_in": title_rec.get("certification_in"),
        "genres": title_rec.get("genres"),
        "mood": title_rec.get("mood"),
        "themes": title_rec.get("themes"),
        "intensity": title_rec.get("intensity"),
        "watch_with": title_rec.get("watch_with"),
        "content_notes": title_rec.get("content_notes"),
        "hook": title_rec.get("hook"),
        "overview": title_rec.get("overview"),
        "director_or_creator": title_rec.get("director_or_creator"),
        "top_cast": title_rec.get("top_cast"),
        "free_to_watch": title_rec.get("free_to_watch"),
        "where_to_watch": title_rec.get("where_to_watch", []),
        "tmdb_url": title_rec.get("tmdb_url"),
        "watch_page_url": title_rec.get("watch_page_url"),
        "poster_url": title_rec.get("poster_url"),
        "imdb_url": title_rec.get("imdb_url"),
        "data_as_of": title_rec.get("data_as_of"),
    }


def build_chunks(
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_CHUNKS_PATH,
) -> list[dict[str, Any]]:
    """Create 1 atomic chunk per title_id and persist to data/processed/chunks.json."""
    titles = json.loads(input_path.read_text(encoding="utf-8"))
    chunks: list[dict[str, Any]] = []
    for rec in titles:
        chunks.append(
            {
                "id": str(rec["title_id"]),
                "document": build_document_text(rec),
                "metadata": build_metadata(rec),
                "display": build_display_record(rec),
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return chunks
