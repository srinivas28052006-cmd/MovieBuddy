"""Phase 4: Hybrid retrieval (metadata filters + FastEmbed/ChromaDB + 'more like' + relaxation)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.vector_store import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_CHROMA_DIR,
    get_chroma_collection,
    get_embedding_model,
)

LANGUAGES = (
    "English",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Kannada",
    "Korean",
    "Japanese",
    "Spanish",
    "French",
)

INDUSTRY_TO_LANGUAGE = {
    "sandalwood": "Kannada",
    "bollywood": "Hindi",
    "kollywood": "Tamil",
    "tollywood": "Telugu",
    "mollywood": "Malayalam",
    "hollywood": "English",
}

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime": "Amazon Prime Video",
    "hotstar": "JioHotstar",
    "jiohotstar": "JioHotstar",
    "disney+ hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "sun nxt": "Sun NXT",
    "sunnxt": "Sun NXT",
    "mx player": "MX Player",
    "youtube": "YouTube",
    "apple tv": "Apple TV",
    "lionsgate": "Lionsgate Play",
    "vi movies": "Vi Movies and TV",
    "manoramamax": "ManoramaMAX",
    "aha": "aha",
}

AVOID_NOTE_ALIASES = {
    "violence": "Violence",
    "gore": "Gore",
    "sexual": "Sexual content",
    "nudity": "Sexual content",
    "sex": "Sexual content",
    "drugs": "Drugs",
    "suicide": "Suicide or self harm",
    "self harm": "Suicide or self harm",
    "self-harm": "Suicide or self harm",
    "profanity": "Strong language",
    "strong language": "Strong language",
    "cursing": "Strong language",
}


@dataclass
class QueryFilters:
    """Structured filters extracted from a natural-language user request."""

    vibe_query: str
    title_type: str | None = None
    languages: list[str] = field(default_factory=list)
    eras: list[str] = field(default_factory=list)
    release_year: int | None = None
    min_release_year: int | None = None
    max_release_year: int | None = None
    exact_runtime_min: int | None = None
    min_runtime_min: int | None = None
    min_runtime_inclusive: bool = True
    max_runtime_min: int | None = None
    max_runtime_inclusive: bool = True
    max_seasons: int | None = None
    platforms: list[str] = field(default_factory=list)
    free_to_watch: bool | None = None
    family_safe: bool = False
    intensity: str | None = None
    watch_with: str | None = None
    avoid_notes: list[str] = field(default_factory=list)
    require_genre: str | None = None
    more_like_title: str | None = None


@lru_cache(maxsize=1)
def load_display_index(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> dict[str, dict[str, Any]]:
    """Load title_id -> display record mapping once into memory."""
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    return {c["id"]: c["display"] for c in chunks}


@lru_cache(maxsize=1)
def _load_title_lookup(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> dict[str, list[str]]:
    """Map lowercased title and original_title to matching title_ids."""
    index = load_display_index(chunks_path)
    lookup: dict[str, list[str]] = {}
    for tid, rec in index.items():
        for key in ("title", "original_title"):
            val = (rec.get(key) or "").strip().lower()
            if val:
                lookup.setdefault(val, []).append(tid)
    return lookup


def find_title_id(title_query: str, chunks_path: Path = DEFAULT_CHUNKS_PATH) -> str | None:
    """Resolve a user-supplied title name to a dataset title_id (exact or fuzzy)."""
    q = title_query.strip().lower()
    if not q:
        return None
    lookup = _load_title_lookup(chunks_path)
    if q in lookup:
        return lookup[q][0]

    # Substring fallback if unique or strong match
    matches = get_close_matches(q, list(lookup.keys()), n=1, cutoff=0.78)
    if matches:
        return lookup[matches[0]][0]
    return None


def parse_query_filters(query: str) -> QueryFilters:
    """Deterministically extract structured filters, vibe text, and 'more like' seed."""
    q_lower = query.lower().strip()
    filters = QueryFilters(vibe_query=query.strip())

    # "More like <title>" detection
    m_like = re.search(
        r"(?:more\s+like|similar\s+to|movies\s+like|series\s+like|shows\s+like)\s+[\"']?([^,.\n\"']+)[\"']?",
        q_lower,
    )
    if m_like:
        candidate = re.split(r"\b(?:with|but|under|on|in|for|no)\b", m_like.group(1))[0].strip()
        if candidate:
            filters.more_like_title = candidate

    # Type: Movie or Series
    if re.search(r"\b(series|tv\s+show|shows|web\s+series|seasons?|episodes?|binge)\b", q_lower):
        filters.title_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", q_lower):
        filters.title_type = "Movie"

    # Languages & industry aliases
    langs: list[str] = []
    for lang in LANGUAGES:
        if re.search(rf"\b{re.escape(lang.lower())}\b", q_lower):
            langs.append(lang)
    for alias, lang in INDUSTRY_TO_LANGUAGE.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_lower) and lang not in langs:
            langs.append(lang)
    filters.languages = langs

    # Era (e.g. 1990s, 90s, 2010s) or exact year
    for era_m in re.finditer(r"\b(19\d0|20\d0)s\b", q_lower):
        era = f"{era_m.group(1)}s"
        if era not in filters.eras:
            filters.eras.append(era)
    short_era = re.search(r"\b([789]0)s\b", q_lower)
    if short_era:
        era = f"19{short_era.group(1)}s"
        if era not in filters.eras:
            filters.eras.append(era)
    if not filters.eras:
        after_m = re.search(r"\b(after|since|from)\s+(19\d{2}|20[0-2]\d)\b", q_lower)
        before_m = re.search(r"\bbefore\s+(19\d{2}|20[0-2]\d)\b", q_lower)
        if after_m:
            yr = int(after_m.group(2))
            filters.min_release_year = yr + 1 if after_m.group(1) == "after" else yr
        elif before_m:
            filters.max_release_year = int(before_m.group(1)) - 1
        else:
            yr_m = re.search(r"\b(19\d{2}|20[0-2]\d)\b", q_lower)
            if yr_m:
                filters.release_year = int(yr_m.group(1))

    # Runtime / length (minutes & hours converted to minutes)
    def _to_minutes(val_str: str, unit_str: str) -> int:
        val = float(val_str)
        return int(round(val * 60)) if unit_str.lower().startswith("h") else int(round(val))

    unit_pat = r"(?:hr|hrs|hour|hours|min|mins|minute|minutes)"
    between_m = re.search(
        rf"\bbetween\s+(\d+(?:\.\d+)?)\s*(?:({unit_pat})\s+)?(?:and|to|-)\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b",
        q_lower,
    )
    gt_m = re.search(
        rf"\b(?:more\s+than|longer\s+than|greater\s+than|over|above)\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b",
        q_lower,
    )
    at_least_m = re.search(
        rf"\b(?:at\s+least|minimum)\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b",
        q_lower,
    )
    lt_strict_m = re.search(
        rf"\b(?:shorter\s+than|less\s+than|below)\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b",
        q_lower,
    )
    lt_inc_m = re.search(
        rf"\b(?:under|max|maximum|within|at\s+most|up\s+to)\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b",
        q_lower,
    )
    exact_m = re.search(
        rf"(?:\bexactly\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b|"
        rf"\bduration\s+of\s+(\d+(?:\.\d+)?)\s*({unit_pat})\b|"
        rf"\bwith\s+(?:a\s+)?(\d+(?:\.\d+)?)\s*({unit_pat})\s+duration\b|"
        rf"\bof\s+(\d+(?:\.\d+)?)\s*({unit_pat})\s+duration\b|"
        rf"\b(\d+(?:\.\d+)?)\s*({unit_pat})\s+(?:long|duration|runtime)\b)",
        q_lower,
    )

    if between_m:
        u1 = between_m.group(2) or between_m.group(4)
        u2 = between_m.group(4)
        low = _to_minutes(between_m.group(1), u1)
        high = _to_minutes(between_m.group(3), u2)
        filters.min_runtime_min = min(low, high)
        filters.min_runtime_inclusive = True
        filters.max_runtime_min = max(low, high)
        filters.max_runtime_inclusive = True
    else:
        if gt_m:
            filters.min_runtime_min = _to_minutes(gt_m.group(1), gt_m.group(2))
            filters.min_runtime_inclusive = False
        elif at_least_m:
            filters.min_runtime_min = _to_minutes(at_least_m.group(1), at_least_m.group(2))
            filters.min_runtime_inclusive = True

        if lt_strict_m:
            filters.max_runtime_min = _to_minutes(lt_strict_m.group(1), lt_strict_m.group(2))
            filters.max_runtime_inclusive = False
        elif lt_inc_m:
            filters.max_runtime_min = _to_minutes(lt_inc_m.group(1), lt_inc_m.group(2))
            filters.max_runtime_inclusive = True
        elif exact_m and not gt_m and not at_least_m:
            groups = [g for g in exact_m.groups() if g is not None]
            filters.exact_runtime_min = _to_minutes(groups[0], groups[1])
        elif re.search(r"\bshort\s+(movie|film)\b", q_lower) and filters.max_runtime_min is None:
            filters.max_runtime_min = 100
            filters.max_runtime_inclusive = True

    season_m = re.search(r"(?:under|less\s+than|max|up\s+to)\s+(\d+)\s*seasons?\b", q_lower)
    if season_m:
        filters.max_seasons = int(season_m.group(1))

    # Platforms
    platforms: list[str] = []
    for alias, pgroup in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_lower) and pgroup not in platforms:
            platforms.append(pgroup)
    filters.platforms = platforms

    # Free to watch
    if re.search(r"\b(free\s+to\s+watch|watch\s+for\s+free|free\s+movies|free\s+series|free\s+on)\b", q_lower) or re.search(r"\bfree\b", q_lower):
        if "ad-free" not in q_lower and "stress-free" not in q_lower and "spoiler-free" not in q_lower:
            filters.free_to_watch = True

    # Intensity
    if re.search(r"\b(light|lighthearted|light-hearted|chill|easy|cozy|feel\s+good|feel-good)\b", q_lower):
        filters.intensity = "Light"
    elif re.search(r"\b(heavy|intense|dark|gritty|bleak)\b", q_lower):
        filters.intensity = "Heavy"

    # Watch with & family safety
    if re.search(r"\b(family|kids?|children|parents)\b", q_lower):
        filters.watch_with = "Family"
        filters.family_safe = True
    elif re.search(r"\b(friends|squad|boys|girls|hostel)\b", q_lower):
        filters.watch_with = "Friends"
    elif re.search(r"\b(date|girlfriend|boyfriend|partner|couple)\b", q_lower):
        filters.watch_with = "Date"
    elif re.search(r"\balone\b", q_lower):
        filters.watch_with = "Alone"

    # Genre hint for strict thriller/comedy/etc. when paired with family
    if "thriller" in q_lower:
        filters.require_genre = "Thriller"

    # Content to avoid
    avoid: list[str] = []
    if re.search(r"\b(no|avoid|without)\b", q_lower):
        for kw, note in AVOID_NOTE_ALIASES.items():
            if kw in q_lower and note not in avoid:
                avoid.append(note)
    if filters.family_safe:
        for note in ("Sexual content", "Gore", "Adults only (A)", "Suicide or self harm", "Drugs"):
            if note not in avoid:
                avoid.append(note)
    filters.avoid_notes = avoid

    return filters


def _build_chroma_where(f: QueryFilters) -> dict[str, Any] | None:
    """Translate scalar filters into a valid ChromaDB 'where' clause."""
    clauses: list[dict[str, Any]] = []
    if f.title_type:
        clauses.append({"type": f.title_type})
    if len(f.languages) == 1:
        clauses.append({"language": f.languages[0]})
    elif len(f.languages) > 1:
        clauses.append({"language": {"$in": f.languages}})
    if len(f.eras) == 1:
        clauses.append({"era": f.eras[0]})
    elif len(f.eras) > 1:
        clauses.append({"era": {"$in": f.eras}})
    if f.release_year is not None:
        clauses.append({"release_year": f.release_year})
    if f.min_release_year is not None:
        clauses.append({"release_year": {"$gte": f.min_release_year}})
    if f.max_release_year is not None:
        clauses.append({"release_year": {"$lte": f.max_release_year}})
    if f.exact_runtime_min is not None:
        clauses.append({"runtime_min": f.exact_runtime_min})
    if f.min_runtime_min is not None:
        op = "$gte" if f.min_runtime_inclusive else "$gt"
        clauses.append({"runtime_min": {op: f.min_runtime_min}})
    if f.max_runtime_min is not None:
        op = "$lte" if f.max_runtime_inclusive else "$lt"
        clauses.append({"runtime_min": {op: f.max_runtime_min}})
    if f.max_seasons is not None:
        clauses.append({"seasons": {"$lte": f.max_seasons}})
    if f.free_to_watch is True:
        clauses.append({"free_to_watch": True})
    if f.family_safe:
        clauses.append({"certification_in": {"$nin": ["A", "Unknown"]}})
    if f.intensity:
        clauses.append({"intensity": f.intensity})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(rec: dict[str, Any], f: QueryFilters) -> bool:
    """Apply strict numerical runtime checks and multi-value string filters."""
    if (
        f.exact_runtime_min is not None
        or f.min_runtime_min is not None
        or f.max_runtime_min is not None
    ):
        rt = rec.get("runtime_min")
        if rt is None:
            return False
        rt_val = int(rt)
        if f.exact_runtime_min is not None and rt_val != f.exact_runtime_min:
            return False
        if f.min_runtime_min is not None:
            if f.min_runtime_inclusive and rt_val < f.min_runtime_min:
                return False
            if not f.min_runtime_inclusive and rt_val <= f.min_runtime_min:
                return False
        if f.max_runtime_min is not None:
            if f.max_runtime_inclusive and rt_val > f.max_runtime_min:
                return False
            if not f.max_runtime_inclusive and rt_val >= f.max_runtime_min:
                return False

    if f.platforms:
        rec_platforms = {
            w.get("platform_group") for w in rec.get("where_to_watch", []) if w.get("platform_group")
        }
        if not any(p in rec_platforms for p in f.platforms):
            return False

    if f.watch_with:
        ww = (rec.get("watch_with") or "").lower()
        if f.watch_with.lower() not in ww:
            return False

    if f.require_genre:
        genres = (rec.get("genres") or "").lower()
        if f.require_genre.lower() not in genres:
            return False

    if f.avoid_notes:
        notes = (rec.get("content_notes") or "").lower()
        for bad in f.avoid_notes:
            if bad.lower() in notes:
                return False

    return True


def _dedupe_watch_options(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate identical (platform_group, access_type) watch entries."""
    seen: set[tuple[str | None, str | None]] = set()
    deduped: list[dict[str, Any]] = []
    for opt in options:
        key = (opt.get("platform_group"), opt.get("access_type"))
        if key not in seen:
            seen.add(key)
            deduped.append(opt)
    return deduped


def _run_vector_search(
    f: QueryFilters,
    chroma_dir: Path,
    chunks_path: Path,
    top_k: int = 5,
    exclude_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Execute ChromaDB query + post-filters; returns (picks, seed_not_found)."""
    display_index = load_display_index(chunks_path)
    collection = get_chroma_collection(chroma_dir=chroma_dir)
    where = _build_chroma_where(f)

    seed_id: str | None = None
    seed_not_found = False
    query_vec: list[float]

    if f.more_like_title:
        seed_id = find_title_id(f.more_like_title, chunks_path=chunks_path)
        if seed_id:
            got = collection.get(ids=[seed_id], include=["embeddings"])
            if got["embeddings"] is not None and len(got["embeddings"]) > 0:
                query_vec = [float(x) for x in got["embeddings"][0]]
            else:
                model = get_embedding_model()
                query_vec = next(model.embed([f.vibe_query])).tolist()
        else:
            seed_not_found = True
            model = get_embedding_model()
            query_vec = next(model.embed([f.vibe_query])).tolist()
    else:
        model = get_embedding_model()
        query_vec = next(model.embed([f.vibe_query])).tolist()

    fetch_n = min(150, collection.count())
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": max(fetch_n, top_k),
        "include": ["distances"],
    }
    if where:
        kwargs["where"] = where

    res = collection.query(**kwargs)
    ids = res["ids"][0] if res.get("ids") else []
    dists = res["distances"][0] if res.get("distances") else []

    excluded = set(exclude_ids or ())
    candidates: list[tuple[float, dict[str, Any]]] = []
    for tid, dist in zip(ids, dists):
        if (seed_id and tid == seed_id) or tid in excluded:
            continue
        rec = display_index.get(tid)
        if not rec or not _passes_post_filters(rec, f):
            continue
        rating_boost = float(rec.get("rating") or 0.0) * 0.01
        score = (1.0 - float(dist)) + rating_boost
        candidates.append((score, rec))

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    picks: list[dict[str, Any]] = []
    for _, rec in candidates[:top_k]:
        cleaned_rec = dict(rec)
        cleaned_rec["where_to_watch"] = _dedupe_watch_options(rec.get("where_to_watch", []))
        picks.append(cleaned_rec)
    return picks, seed_not_found


def _suggest_relaxations(
    f: QueryFilters,
    chroma_dir: Path,
    chunks_path: Path,
) -> list[str]:
    """Identify which single filter, when relaxed, yields matching titles."""
    suggestions: list[str] = []
    relax_checks: list[tuple[str, dict[str, Any]]] = []

    if f.free_to_watch:
        relax_checks.append(("free to watch", {"free_to_watch": None}))
    if f.platforms:
        relax_checks.append((f"platform ({', '.join(f.platforms)})", {"platforms": []}))
    if f.exact_runtime_min is not None:
        relax_checks.append((f"exact duration ({f.exact_runtime_min} min)", {"exact_runtime_min": None}))
    if f.min_runtime_min is not None:
        op_txt = ">=" if f.min_runtime_inclusive else ">"
        relax_checks.append((f"duration ({op_txt} {f.min_runtime_min} min)", {"min_runtime_min": None}))
    if f.max_runtime_min is not None:
        op_txt = "<=" if f.max_runtime_inclusive else "<"
        relax_checks.append((f"duration ({op_txt} {f.max_runtime_min} min)", {"max_runtime_min": None}))
    if f.intensity:
        relax_checks.append((f"intensity ({f.intensity})", {"intensity": None}))
    if f.languages:
        relax_checks.append((f"language ({', '.join(f.languages)})", {"languages": []}))
    if f.title_type:
        relax_checks.append((f"type ({f.title_type})", {"title_type": None}))
    if f.watch_with:
        relax_checks.append((f"watch-with ({f.watch_with})", {"watch_with": None}))

    for label, overrides in relax_checks:
        relaxed = QueryFilters(**{**f.__dict__, **overrides})
        picks, _ = _run_vector_search(relaxed, chroma_dir=chroma_dir, chunks_path=chunks_path, top_k=1)
        if picks:
            suggestions.append(label)
        if len(suggestions) >= 3:
            break
    return suggestions


def get_title_details(
    title_query: str,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
) -> dict[str, Any] | None:
    """Look up a specific title's grounded dataset record."""
    tid = find_title_id(title_query, chunks_path=chunks_path)
    if not tid:
        return None
    rec = load_display_index(chunks_path).get(tid)
    if not rec:
        return None
    cleaned = dict(rec)
    cleaned["where_to_watch"] = _dedupe_watch_options(rec.get("where_to_watch", []))
    return cleaned


def merge_filters(base: QueryFilters, refinement: QueryFilters) -> QueryFilters:
    """Merge a follow-up filter refinement onto a prior QueryFilters context."""
    return QueryFilters(
        vibe_query=base.vibe_query if refinement.vibe_query == "" else f"{base.vibe_query} {refinement.vibe_query}".strip(),
        title_type=refinement.title_type or base.title_type,
        languages=refinement.languages or base.languages,
        eras=refinement.eras or base.eras,
        release_year=refinement.release_year if refinement.release_year is not None else base.release_year,
        min_release_year=refinement.min_release_year if refinement.min_release_year is not None else base.min_release_year,
        max_release_year=refinement.max_release_year if refinement.max_release_year is not None else base.max_release_year,
        max_runtime_min=refinement.max_runtime_min if refinement.max_runtime_min is not None else base.max_runtime_min,
        max_seasons=refinement.max_seasons if refinement.max_seasons is not None else base.max_seasons,
        platforms=refinement.platforms or base.platforms,
        free_to_watch=refinement.free_to_watch if refinement.free_to_watch is not None else base.free_to_watch,
        family_safe=refinement.family_safe or base.family_safe,
        intensity=refinement.intensity or base.intensity,
        watch_with=refinement.watch_with or base.watch_with,
        avoid_notes=refinement.avoid_notes or base.avoid_notes,
        require_genre=refinement.require_genre or base.require_genre,
        more_like_title=refinement.more_like_title or base.more_like_title,
    )


def retrieve_recommendations(
    query: str,
    top_k: int = 5,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    exclude_ids: set[str] | None = None,
    filters_override: QueryFilters | None = None,
) -> dict[str, Any]:
    """Run hybrid retrieval and return grounded picks, parsed filters, and relaxation hints."""
    filters = filters_override or parse_query_filters(query)
    picks, seed_not_found = _run_vector_search(
        filters,
        chroma_dir=chroma_dir,
        chunks_path=chunks_path,
        top_k=top_k,
        exclude_ids=exclude_ids,
    )
    relaxations: list[str] = []
    if not picks:
        relaxations = _suggest_relaxations(filters, chroma_dir=chroma_dir, chunks_path=chunks_path)

    return {
        "query": query,
        "filters": filters,
        "picks": picks,
        "seed_not_found": seed_not_found,
        "relax_suggestions": relaxations,
    }


def is_missing_value(val: Any, field_name: str | None = None) -> bool:
    """Treat None, empty strings, whitespace-only strings, and empty lists as missing."""
    if val is None:
        return True
    if isinstance(val, str):
        stripped = val.strip()
        if stripped == "":
            return True
        if field_name == "certification_in" and stripped.lower() == "unknown":
            return True
        return False
    if isinstance(val, (list, tuple, set, dict)) and len(val) == 0:
        return True
    return False


def query_missing_field(
    field_name: str,
    title_type: str | None = None,
    top_k: int = 5,
    exclude_ids: set[str] | None = None,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
) -> dict[str, Any]:
    """Deterministically filter all 3,000 dataset records for a missing/empty field."""
    display_index = load_display_index(chunks_path)
    excluded = set(exclude_ids or ())
    matches: list[dict[str, Any]] = []

    for tid, rec in display_index.items():
        if tid in excluded:
            continue
        if title_type and rec.get("type") != title_type:
            continue
        if is_missing_value(rec.get(field_name), field_name=field_name):
            cleaned = dict(rec)
            cleaned["where_to_watch"] = _dedupe_watch_options(rec.get("where_to_watch", []))
            matches.append(cleaned)

    total_matches = len(matches)
    return {
        "field_name": field_name,
        "title_type": title_type,
        "total_matches": total_matches,
        "picks": matches[:top_k],
    }
