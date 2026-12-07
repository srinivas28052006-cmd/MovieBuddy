"""Session conversation memory for Movie Buddy."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from src.retriever import QueryFilters

MAX_SESSIONS = 200


@dataclass
class SessionState:
    """Tracks per-session recommendations, filters, and shown title_ids."""

    shown_ids: set[str] = field(default_factory=set)
    last_picks: list[dict[str, Any]] = field(default_factory=list)
    last_filters: QueryFilters | None = None
    last_query: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)


class SessionStore:
    """Bounded in-memory session store safe for Render 512 MB RAM."""

    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self._sessions: OrderedDict[str, SessionState] = OrderedDict()
        self._max_sessions = max_sessions

    def get(self, session_id: str) -> SessionState:
        sid = (session_id or "default").strip() or "default"
        if sid in self._sessions:
            self._sessions.move_to_end(sid)
            return self._sessions[sid]
        state = SessionState()
        self._sessions[sid] = state
        if len(self._sessions) > self._max_sessions:
            self._sessions.popitem(last=False)
        return state

    def record_turn(
        self,
        session_id: str,
        user_message: str,
        bot_reply: str,
        picks: list[dict[str, Any]] | None = None,
        filters: QueryFilters | None = None,
    ) -> None:
        state = self.get(session_id)
        state.history.append({"user": user_message, "bot": bot_reply})
        if len(state.history) > 20:
            state.history = state.history[-20:]
        if picks:
            state.last_picks = picks
            state.shown_ids.update(p["title_id"] for p in picks if p.get("title_id"))
        if filters is not None:
            state.last_filters = filters
            state.last_query = user_message


SESSION_STORE = SessionStore()
