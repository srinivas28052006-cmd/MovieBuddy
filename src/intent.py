"""Intent detection for Movie Buddy before touching the movie dataset."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    PERSONAL_INFO = "personal_info"
    GENERAL_CONVERSATION = "general_conversation"
    CLARIFICATION_NEEDED = "clarification_needed"
    FOLLOW_UP = "follow_up"
    MOVIE_DETAILS = "movie_details"
    SIMILAR_MOVIES = "similar_movies"
    MISSING_FIELD_QUERY = "missing_field_query"
    MOVIE_RECOMMENDATION = "movie_recommendation"


@dataclass
class IntentResult:
    intent: Intent
    target_title: str | None = None
    detail_aspect: str | None = None
    follow_up_kind: str | None = None
    missing_field: str | None = None
    title_type: str | None = None


MISSING_FIELD_ALIASES = {
    "title": "title",
    "titles": "title",
    "name": "title",
    "names": "title",
    "rating": "rating",
    "ratings": "rating",
    "score": "rating",
    "scores": "rating",
    "release year": "release_year",
    "release years": "release_year",
    "release date": "release_year",
    "release dates": "release_year",
    "year": "release_year",
    "years": "release_year",
    "director": "director_or_creator",
    "directors": "director_or_creator",
    "creator": "director_or_creator",
    "creators": "director_or_creator",
    "genre": "genres",
    "genres": "genres",
    "runtime": "runtime_min",
    "duration": "runtime_min",
    "certificate": "certification_in",
    "certification": "certification_in",
}


PERSONAL_PATTERNS = (
    r"\bwhat\s+is\s+my\s+name\b",
    r"\bwhat'?s\s+my\s+name\b",
    r"\bwho\s+am\s+i\b",
    r"\bdo\s+you\s+know\s+(?:my\s+)?(?:name|age|email|address|phone|birthday)\b",
    r"\bmy\s+name\s+is\b",
    r"\bremember\s+my\s+name\b",
    r"\bwhere\s+do\s+i\s+live\b",
    r"\bwhat\s+is\s+my\s+(?:age|job|email|password)\b",
)

GREETING_PATTERNS = (
    r"^(?:hi|hello|hey|yo|hola|namaste|good\s+(?:morning|afternoon|evening))[\s!.,?]*$",
    r"^(?:how\s+are\s+you|how'?s\s+it\s+going|what'?s\s+up)[\s!.,?]*$",
    r"^(?:thanks|thank\s+you|thx|cool|ok|okay|nice|great|awesome|bye|goodbye)[\s!.,?]*$",
    r"^(?:who\s+are\s+you|what\s+can\s+you\s+do|help)[\s!.,?]*$",
)

UNCLEAR_SINGLE_WORDS = {
    "suggest",
    "recommend",
    "recommendation",
    "movie",
    "movies",
    "series",
    "watch",
    "good",
    "best",
    "something",
    "anything",
    "idk",
    "hmm",
    "ok",
    "what",
    "why",
    "test",
}


def detect_intent(query: str, has_active_session: bool = False) -> IntentResult:
    """Classify user query into one of the 6+ core intents before dataset retrieval."""
    text = (query or "").strip()
    lower = text.lower()

    # 1. Personal information queries (never route to movie search / 'Your Name')
    for pat in PERSONAL_PATTERNS:
        if re.search(pat, lower):
            return IntentResult(intent=Intent.PERSONAL_INFO)

    # 2. General conversation (greetings, thanks, capabilities)
    for pat in GREETING_PATTERNS:
        if re.match(pat, lower):
            return IntentResult(intent=Intent.GENERAL_CONVERSATION)

    # 3. Follow-up questions (more, similar, attribute of last pick, or filter refinement)
    if re.match(r"^(?:show\s+me\s+more|more|more\s+options|more\s+picks|next|another|other\s+ones)[\s!.,?]*$", lower):
        return IntentResult(intent=Intent.FOLLOW_UP, follow_up_kind="more")

    if re.match(r"^(?:similar\s+movies|similar\s+ones|more\s+like\s+(?:that|this|it)|similar)[\s!.,?]*$", lower):
        return IntentResult(intent=Intent.FOLLOW_UP, follow_up_kind="similar")

    m_attr = re.search(
        r"\b(?:its|it'?s|that\s+movie'?s|the\s+first\s+one'?s)\s+(rating|director|creator|cast|runtime|year|genre|genres|plot|overview|platform|streaming|where\s+to\s+watch)\b",
        lower,
    )
    if m_attr or re.match(r"^(?:what\s+about\s+its|where\s+can\s+i\s+watch\s+it|who\s+directed\s+it|how\s+long\s+is\s+it)\b", lower):
        aspect = m_attr.group(1) if m_attr else (
            "where_to_watch" if "watch" in lower else
            "director" if "direct" in lower else
            "runtime" if "long" in lower else
            "rating" if "rating" in lower else "summary"
        )
        return IntentResult(intent=Intent.FOLLOW_UP, follow_up_kind="detail", detail_aspect=aspect)

    if has_active_session and re.match(
        r"^(?:(?:give|show)(?:\s+me)?|only|filter\s+by|make\s+it|how\s+about)\s+(?:(?:hindi|kannada|tamil|telugu|malayalam|english|korean|japanese|spanish|french)(?:\s+movies?|\s+series)?|movies?\s+(?:released\s+)?(?:after|before|from|since)\s+\d{4}|series|free|light|heavy|after\s+\d{4}|before\s+\d{4})",
        lower,
    ):
        return IntentResult(intent=Intent.FOLLOW_UP, follow_up_kind="refine")

    # 4. Similar movie recommendations ("more like <title>", "similar to <title>")
    m_sim = re.search(
        r"(?:more\s+like|similar\s+to|movies\s+like|series\s+like|shows\s+like)\s+[\"']?([^,.\n\"']+)[\"']?",
        lower,
    )
    if m_sim:
        seed = re.split(r"\b(?:with|but|under|on|in|for|no)\b", m_sim.group(1))[0].strip()
        return IntentResult(intent=Intent.SIMILAR_MOVIES, target_title=seed)

    # 5. Movie details & facts ("tell me about <title>", "rating of <title>", "who directed <title>")
    m_det = re.match(
        r"^(?:tell\s+me\s+about|what\s+is\s+the\s+(?:rating|plot|overview|genre|genres|runtime|release\s+year|director)\s+of|who\s+directed|where\s+can\s+i\s+watch|details\s+(?:of|for|about))\s+[\"']?([^?.!\n\"']+)[\"']?[\s?.!]*$",
        lower,
    )
    if m_det:
        target = m_det.group(1).strip()
        aspect = (
            "rating" if "rating" in lower else
            "director" if "directed" in lower else
            "where_to_watch" if "watch" in lower else
            "overview" if "plot" in lower or "overview" in lower else
            "all"
        )
        return IntentResult(intent=Intent.MOVIE_DETAILS, target_title=target, detail_aspect=aspect)

    # 5b. Negative / missing-value dataset queries ("movies without titles", "without ratings", etc.)
    m_missing = re.search(
        r"\b(?:without|missing|no|empty|null|lacking|don'?t\s+have|do\s+not\s+have)\s+(?:a\s+|an\s+|any\s+)?("
        + "|".join(sorted((re.escape(k) for k in MISSING_FIELD_ALIASES), key=len, reverse=True))
        + r")\b",
        lower,
    )
    if m_missing:
        field_key = MISSING_FIELD_ALIASES[m_missing.group(1)]
        t_type = (
            "Series"
            if re.search(r"\b(series|tv\s+shows?)\b", lower)
            else ("Movie" if re.search(r"\b(movies?|films?)\b", lower) else None)
        )
        return IntentResult(
            intent=Intent.MISSING_FIELD_QUERY,
            missing_field=field_key,
            title_type=t_type,
        )

    # 6. Unclear / ambiguous queries
    tokens = re.findall(r"[a-z0-9]+", lower)
    if not tokens or (len(tokens) == 1 and tokens[0] in UNCLEAR_SINGLE_WORDS) or len(text) <= 2:
        return IntentResult(intent=Intent.CLARIFICATION_NEEDED)

    return IntentResult(intent=Intent.MOVIE_RECOMMENDATION)
