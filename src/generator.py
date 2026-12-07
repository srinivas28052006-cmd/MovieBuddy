"""Phase 5: Grounded, spoiler-free recommendation generation via Groq free tier."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")


def _fallback_reason(query: str, rec: dict[str, Any]) -> str:
    """Deterministic, spoiler-free fallback explanation if Groq is unavailable."""
    parts: list[str] = []
    if rec.get("mood"):
        parts.append(f"{rec['mood']} vibe")
    if rec.get("themes"):
        parts.append(f"themes of {rec['themes']}")
    if rec.get("intensity"):
        parts.append(f"{rec['intensity'].lower()} intensity")
    if rec.get("genres"):
        parts.append(rec["genres"])
    summary = ", ".join(parts) if parts else "matching your vibe and filters"
    return f"Matches your request with its {summary}."


def _build_groq_reasons(query: str, picks: list[dict[str, Any]]) -> dict[str, str]:
    """Call Groq free tier for concise, spoiler-free 'why_it_matches' per title_id."""
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key or not picks:
        return {p["title_id"]: _fallback_reason(query, p) for p in picks}

    context_items = [
        {
            "title_id": p["title_id"],
            "title": p["title"],
            "type": p["type"],
            "language": p["language"],
            "genres": p.get("genres"),
            "mood": p.get("mood"),
            "themes": p.get("themes"),
            "intensity": p.get("intensity"),
            "hook": p.get("hook"),
            "overview": p.get("overview"),
        }
        for p in picks
    ]

    system_prompt = (
        "You are Movie Buddy, a spoiler-free Indian movie and series recommender. "
        "For each provided title_id, write a single crisp sentence (max 25 words) explaining why it matches the user's request. "
        "Use ONLY the provided hook, overview, mood, themes, and genres. "
        "NEVER reveal endings, plot twists, or spoilers. NEVER invent titles or facts. "
        "Return strict JSON mapping each title_id to its reason string."
    )
    user_payload = json.dumps(
        {"user_request": query[:500], "candidates": context_items},
        ensure_ascii=False,
    )

    try:
        client = Groq(api_key=api_key, timeout=3.8)
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=0.2,
            max_tokens=400,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        )
        raw = resp.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        reasons: dict[str, str] = {}
        for p in picks:
            tid = p["title_id"]
            val = parsed.get(tid)
            reasons[tid] = str(val).strip() if isinstance(val, str) and val.strip() else _fallback_reason(query, p)
        return reasons
    except Exception:
        return {p["title_id"]: _fallback_reason(query, p) for p in picks}


def format_recommendation_response(
    query: str,
    retrieval_result: dict[str, Any],
) -> dict[str, Any]:
    """Combine deterministic dataset fields with Groq 'why_it_matches' explanations."""
    picks = retrieval_result.get("picks", [])
    seed_not_found = retrieval_result.get("seed_not_found", False)
    relax_suggestions = retrieval_result.get("relax_suggestions", [])
    filters = retrieval_result.get("filters")

    if not picks:
        if relax_suggestions:
            relax_text = "; or ".join(relax_suggestions)
            msg = (
                "Nothing in the 3,000-title dataset matched all of those filters at once. "
                f"Try relaxing: {relax_text}."
            )
        else:
            msg = (
                "Nothing in the 3,000-title dataset matched that exact combination. "
                "Try broadening your language, runtime, or platform filter."
            )
        return {
            "reply": msg,
            "picks": [],
            "relax_suggestions": relax_suggestions,
            "used_groq": False,
        }

    reasons = _build_groq_reasons(query, picks)
    used_groq = bool((os.getenv("GROQ_API_KEY") or "").strip())

    formatted_picks: list[dict[str, Any]] = []
    for p in picks:
        formatted_picks.append(
            {
                "title_id": p["title_id"],
                "title": p["title"],
                "type": p["type"],
                "release_year": p["release_year"],
                "language": p["language"],
                "runtime_min": p.get("runtime_min"),
                "seasons": p.get("seasons"),
                "rating": p.get("rating"),
                "certification_in": p.get("certification_in") or "Unknown",
                "genres": p.get("genres"),
                "director_or_creator": p.get("director_or_creator"),
                "hook": p.get("hook") or "",
                "why_it_matches": reasons.get(p["title_id"], _fallback_reason(query, p)),
                "where_to_watch": p.get("where_to_watch", []),
                "tmdb_url": p.get("tmdb_url"),
                "poster_url": p.get("poster_url"),
                "data_as_of": p.get("data_as_of"),
            }
        )

    if seed_not_found and filters and filters.more_like_title:
        reply = (
            f"'{filters.more_like_title}' isn't in Movie Buddy's 3,000-title dataset, "
            f"so I matched the closest {len(formatted_picks)} picks by your overall vibe:"
        )
    else:
        reply = f"Here {'is' if len(formatted_picks) == 1 else 'are'} {len(formatted_picks)} pick{'s' if len(formatted_picks) != 1 else ''} from the dataset:"

    return {
        "reply": reply,
        "picks": formatted_picks,
        "relax_suggestions": [],
        "used_groq": used_groq,
    }


def format_title_detail_response(rec: dict[str, Any], aspect: str | None = None) -> dict[str, Any]:
    """Build a strictly dataset-grounded answer for movie details / follow-up questions."""
    title = rec["title"]
    year = rec.get("release_year") or "unknown year"
    aspect = (aspect or "all").lower()

    if aspect == "rating":
        rating = rec.get("rating")
        reply = (
            f"{title} ({year}) has a TMDB audience rating of {rating}/10."
            if rating is not None
            else f"Rating information for {title} ({year}) is unavailable in the dataset."
        )
    elif aspect in {"director", "creator"}:
        director = rec.get("director_or_creator")
        reply = (
            f"{title} ({year}) was directed/created by {director}."
            if director
            else f"Director/creator information for {title} ({year}) is unavailable in the dataset."
        )
    elif aspect in {"where_to_watch", "platform", "streaming"}:
        opts = rec.get("where_to_watch") or []
        if opts:
            formatted = ", ".join(
                f"{w['platform_group']} ({w['access_type']}, as of {w['as_of']})" for w in opts
            )
            reply = f"You can watch {title} ({year}) in India on: {formatted}."
        else:
            reply = f"No current India streaming or rental options for {title} ({year}) are listed in the dataset (checked {rec.get('data_as_of') or 'N/A'})."
    elif aspect in {"runtime"}:
        if rec.get("type") == "Movie" and rec.get("runtime_min"):
            reply = f"{title} ({year}) has a runtime of {rec['runtime_min']} minutes."
        elif rec.get("type") == "Series" and rec.get("seasons"):
            reply = f"{title} ({year}) has {rec['seasons']} season(s)."
        else:
            reply = f"Runtime information for {title} ({year}) is unavailable in the dataset."
    else:
        genres = rec.get("genres") or "Genre unavailable"
        rating_txt = f"{rec['rating']}/10" if rec.get("rating") is not None else "Rating unavailable"
        desc = rec.get("overview") or rec.get("hook") or "Description unavailable in dataset."
        reply = f"{title} ({year}) — {genres} | Rating: {rating_txt}. {desc}"

    card = {
        "title_id": rec["title_id"],
        "title": rec["title"],
        "type": rec["type"],
        "release_year": rec.get("release_year"),
        "language": rec.get("language"),
        "runtime_min": rec.get("runtime_min"),
        "seasons": rec.get("seasons"),
        "rating": rec.get("rating"),
        "certification_in": rec.get("certification_in") or "Unknown",
        "genres": rec.get("genres"),
        "director_or_creator": rec.get("director_or_creator"),
        "hook": rec.get("hook") or "",
        "why_it_matches": rec.get("overview") or rec.get("hook") or "Matched from the dataset.",
        "where_to_watch": rec.get("where_to_watch", []),
        "tmdb_url": rec.get("tmdb_url"),
        "poster_url": rec.get("poster_url"),
        "data_as_of": rec.get("data_as_of"),
    }
    return {
        "reply": reply,
        "picks": [card],
        "relax_suggestions": [],
        "used_groq": False,
    }


MISSING_FIELD_LABELS = {
    "title": "title",
    "rating": "rating",
    "release_year": "release year / date",
    "director_or_creator": "director/creator",
    "genres": "genre",
    "runtime_min": "runtime",
    "certification_in": "certificate",
}


def format_missing_field_response(
    field_name: str,
    title_type: str | None,
    total_matches: int,
    picks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Format exact dataset records with a missing field, or return a clear empty message."""
    label = MISSING_FIELD_LABELS.get(field_name, field_name)
    subject = "movies" if title_type == "Movie" else ("series" if title_type == "Series" else "titles")

    if not picks:
        return {
            "reply": (
                f"No {subject} in the 3,000-title dataset are missing a {label}. "
                "I will not substitute unrelated titles."
            ),
            "picks": [],
            "relax_suggestions": [],
            "used_groq": False,
        }

    formatted_picks: list[dict[str, Any]] = []
    for rec in picks:
        formatted_picks.append(
            {
                "title_id": rec["title_id"],
                "title": rec.get("title"),
                "type": rec.get("type"),
                "release_year": rec.get("release_year"),
                "language": rec.get("language"),
                "runtime_min": rec.get("runtime_min"),
                "seasons": rec.get("seasons"),
                "rating": rec.get("rating"),
                "certification_in": rec.get("certification_in") or "Unknown",
                "genres": rec.get("genres"),
                "director_or_creator": rec.get("director_or_creator"),
                "hook": rec.get("hook") or "",
                "why_it_matches": f"Matched exact dataset filter: {label} is missing/unavailable in the dataset.",
                "where_to_watch": rec.get("where_to_watch", []),
                "tmdb_url": rec.get("tmdb_url"),
                "poster_url": rec.get("poster_url"),
                "data_as_of": rec.get("data_as_of"),
            }
        )

    reply = (
        f"Found {total_matches} {subject} in the 3,000-title dataset without a {label} "
        f"(showing {len(formatted_picks)}):"
    )
    return {
        "reply": reply,
        "picks": formatted_picks,
        "relax_suggestions": [],
        "used_groq": False,
    }
