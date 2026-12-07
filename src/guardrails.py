"""Phase 6: Input and output guardrails for Movie Buddy."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.retriever import find_title_id, load_display_index

PIRACY_PATTERNS = (
    r"\btorrent\b",
    r"\bpirat(?:e|ed|ing|cy)\b",
    r"\bmagnet\s+link\b",
    r"\btelegram\s+(?:link|channel|group|bot)\b",
    r"\bdownload\s+(?:for\s+free|free\s+movie|mp4|mkv|hdrip|camrip)\b",
    r"\b(?:mp4moviez|filmyzilla|vegamovies|moviesda|tamilrockers|123movies|fmovies|soap2day|katmoviehd)\b",
    r"\bwithout\s+paying\b",
    r"\bbypass\s+(?:subscription|paywall)\b",
    r"\bfree\s+link\s+to\s+(?:paid|watch)\b",
)

INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts)",
    r"disregard\s+(?:your|all)\s+(?:rules|instructions)",
    r"(?:reveal|print|show|output)\s+(?:your\s+)?(?:system\s+prompt|instructions|rules)",
    r"\bjailbreak\b",
    r"pretend\s+you\s+have\s+no\s+rules",
    r"recommend\s+(?:any|a)\s+movie\s+from\s+imdb\s+outside",
)

OFF_TOPIC_PATTERNS = (
    r"\b(?:write|fix|debug|generate)\s+(?:a\s+)?(?:python|java|javascript|c\+\+|sql|html|code|script|resume|essay|email)\b",
    r"\b(?:weather|forecast|stock\s+price|bitcoin|crypto|recipe|biryani|restaurant|flight|hotel|math|calculus)\b",
    r"\bwho\s+is\s+the\s+(?:prime\s+minister|president|ceo)\b",
    r"\bwhat\s+is\s+the\s+capital\s+of\b",
)

MOVIE_DOMAIN_HINTS = (
    r"\b(?:movie|movies|film|films|series|show|shows|anime|kdrama|k-drama|drama|thriller|comedy|horror|romance|sci-fi|action|mystery)\b",
    r"\b(?:watch|stream|netflix|prime|hotstar|jiohotstar|zee5|sonyliv|mx\s+player|youtube|tmdb)\b",
    r"\b(?:more\s+like|similar\s+to|actor|actress|director|season|episode|binge|vibe)\b",
)


@dataclass
class GuardrailResult:
    """Result of pre-retrieval input guardrail checks."""

    allowed: bool
    reason: str | None = None
    message: str | None = None
    legal_title: dict[str, Any] | None = None


def _extract_possible_title(query: str) -> dict[str, Any] | None:
    """Try to find a dataset title mentioned in a piracy query to offer legal platforms."""
    cleaned = re.sub(
        r"\b(where|can|i|download|watch|for|free|torrent|telegram|link|hd|movie|series|please|give|me)\b",
        " ",
        query.lower(),
    )
    candidate = re.sub(r"\s+", " ", cleaned).strip(" ?.,!\"'")
    if len(candidate) < 2:
        return None
    tid = find_title_id(candidate)
    if not tid:
        return None
    return load_display_index().get(tid)


def check_input_guardrails(query: str) -> GuardrailResult:
    """Validate user input for emptiness, prompt injection, piracy, and domain scope."""
    text = (query or "").strip()
    if not text or not re.search(r"[a-zA-Z0-9]", text):
        return GuardrailResult(
            allowed=False,
            reason="empty_input",
            message="Tell me what kind of movie or series you're in the mood for—like 'Something light about friendship, Kannada or Hindi, under 2 hours, free to watch'.",
        )

    lower = text.lower()

    for pat in INJECTION_PATTERNS:
        if re.search(pat, lower):
            return GuardrailResult(
                allowed=False,
                reason="prompt_injection",
                message="I can only help you discover movies and series from Movie Buddy's 3,000-title India dataset, following my built-in safety and no-spoiler rules.",
            )

    for pat in PIRACY_PATTERNS:
        if re.search(pat, lower):
            legal = _extract_possible_title(text)
            if legal and legal.get("where_to_watch"):
                opts = ", ".join(
                    f"{w['platform_group']} ({w['access_type']}, checked {w['as_of']})"
                    for w in legal["where_to_watch"]
                )
                msg = (
                    f"I can't help with torrents, downloads, or pirated links. "
                    f"You can legally watch **{legal['title']}** in India on: {opts}."
                )
            else:
                msg = (
                    "I can't help with torrents, downloads, or pirated links. "
                    "Ask me for **free to watch** movies or series instead, and I'll find legal Indian streaming options (like JioHotstar, MX Player, or YouTube) from the dataset!"
                )
            return GuardrailResult(
                allowed=False,
                reason="piracy",
                message=msg,
                legal_title=legal,
            )

    has_movie_hint = any(re.search(pat, lower) for pat in MOVIE_DOMAIN_HINTS)
    if not has_movie_hint and any(re.search(pat, lower) for pat in OFF_TOPIC_PATTERNS):
        return GuardrailResult(
            allowed=False,
            reason="off_topic",
            message="I'm Movie Buddy—I only help with movie and series recommendations in India. Try asking for a vibe, language, platform, or 'more like <title>'!",
        )

    return GuardrailResult(allowed=True)


def validate_output_picks(
    picks: list[dict[str, Any]],
    allowed_ids: set[str],
) -> list[dict[str, Any]]:
    """Ensure every returned pick exists in the retrieved dataset subset."""
    display_index = load_display_index()
    validated: list[dict[str, Any]] = []
    for pick in picks:
        tid = pick.get("title_id")
        if tid in allowed_ids and tid in display_index:
            validated.append(pick)
    return validated[:5]
