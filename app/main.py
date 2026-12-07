"""Phase 7+: FastAPI web application for Movie Buddy with intent detection & session memory."""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.generator import (
    format_missing_field_response,
    format_recommendation_response,
    format_title_detail_response,
)
from src.guardrails import check_input_guardrails, validate_output_picks
from src.intent import Intent, detect_intent
from src.memory import SESSION_STORE
from src.retriever import (
    QueryFilters,
    get_title_details,
    load_display_index,
    merge_filters,
    parse_query_filters,
    query_missing_field,
    retrieve_recommendations,
)
from src.vector_store import get_chroma_collection, get_embedding_model

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
UI_INDEX_PATH = ROOT_DIR / "ui" / "index.html"
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Warm-load FastEmbed ONNX model, ChromaDB, and display index once at startup."""
    get_embedding_model()
    get_chroma_collection()
    load_display_index()
    yield


app = FastAPI(title="Movie Buddy", version="1.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    """Incoming chat request payload."""

    message: str = Field(..., max_length=1500)
    session_id: str = Field(default="default", max_length=128)


@app.get("/")
def serve_index() -> FileResponse:
    """Serve ui/index.html (Stitch UI) or fallback to app/static/index.html."""
    target = UI_INDEX_PATH if UI_INDEX_PATH.is_file() else STATIC_DIR / "index.html"
    return FileResponse(target)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Health endpoint for Render and local smoke checks."""
    col = get_chroma_collection()
    return {
        "status": "ok",
        "collection_count": col.count(),
        "groq_configured": bool((os.getenv("GROQ_API_KEY") or "").strip()),
    }


def _build_response(
    reply: str,
    picks: list[dict[str, Any]],
    intent: str,
    t0: float,
    guardrail_triggered: str | None = None,
    relax_suggestions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "reply": reply,
        "picks": picks,
        "intent": intent,
        "guardrail_triggered": guardrail_triggered,
        "relax_suggestions": relax_suggestions or [],
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    """Run guardrails, intent detection, session memory, retrieval, and grounded generation."""
    t0 = time.perf_counter()
    guard = check_input_guardrails(req.message)
    if not guard.allowed:
        return _build_response(
            reply=guard.message or "",
            picks=[],
            intent="guardrail",
            t0=t0,
            guardrail_triggered=guard.reason,
        )

    session = SESSION_STORE.get(req.session_id)
    has_context = bool(session.last_filters or session.last_picks)
    intent_res = detect_intent(req.message, has_active_session=has_context)

    if intent_res.intent == Intent.PERSONAL_INFO:
        reply = (
            "I don't know or store personal information like your name, age, or accounts. "
            "I'm Movie Buddy—ask me for a movie or series vibe, language, platform, or 'more like <title>'!"
        )
        SESSION_STORE.record_turn(req.session_id, req.message, reply)
        return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)

    if intent_res.intent == Intent.GENERAL_CONVERSATION:
        reply = (
            "Hi! I'm Movie Buddy. Tell me what mood, language, runtime, or OTT platform you're looking for "
            "(for example, 'Something light about friendship, Kannada or Hindi, under 2 hours, free to watch'), "
            "or ask about a title in my 3,000-title India dataset."
        )
        SESSION_STORE.record_turn(req.session_id, req.message, reply)
        return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)

    if intent_res.intent == Intent.CLARIFICATION_NEEDED:
        reply = (
            "Could you share a bit more detail? For example, mention a mood (light, thriller, cozy), "
            "language (Hindi, Kannada, Malayalam, English, Korean), platform (Netflix, JioHotstar, Prime), "
            "or a movie you liked."
        )
        SESSION_STORE.record_turn(req.session_id, req.message, reply)
        return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)

    if intent_res.intent == Intent.MISSING_FIELD_QUERY:
        res = query_missing_field(
            field_name=intent_res.missing_field or "title",
            title_type=intent_res.title_type,
            top_k=5,
            exclude_ids=session.shown_ids,
        )
        formatted = format_missing_field_response(
            field_name=res["field_name"],
            title_type=res["title_type"],
            total_matches=res["total_matches"],
            picks=res["picks"],
        )
        allowed_ids = {p["title_id"] for p in res["picks"]}
        picks = validate_output_picks(formatted["picks"], allowed_ids)
        SESSION_STORE.record_turn(req.session_id, req.message, formatted["reply"], picks=picks)
        return _build_response(
            reply=formatted["reply"],
            picks=picks,
            intent=intent_res.intent.value,
            t0=t0,
        )

    if intent_res.intent == Intent.MOVIE_DETAILS:
        rec = get_title_details(intent_res.target_title or "")
        if not rec:
            reply = (
                f"'{intent_res.target_title}' is not in Movie Buddy's 3,000-title dataset, "
                "so I don't have verified details for it."
            )
            SESSION_STORE.record_turn(req.session_id, req.message, reply)
            return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)

        formatted = format_title_detail_response(rec, aspect=intent_res.detail_aspect)
        allowed_ids = {rec["title_id"]}
        picks = validate_output_picks(formatted["picks"], allowed_ids)
        SESSION_STORE.record_turn(req.session_id, req.message, formatted["reply"], picks=picks)
        return _build_response(
            reply=formatted["reply"],
            picks=picks,
            intent=intent_res.intent.value,
            t0=t0,
        )

    if intent_res.intent == Intent.FOLLOW_UP:
        kind = intent_res.follow_up_kind
        if kind == "detail":
            if not session.last_picks:
                reply = "Which movie or series are you asking about? Please name the title so I can check the dataset."
                return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)
            target = get_title_details(session.last_picks[0]["title"]) or session.last_picks[0]
            formatted = format_title_detail_response(target, aspect=intent_res.detail_aspect)
            picks = validate_output_picks(formatted["picks"], {target["title_id"]})
            SESSION_STORE.record_turn(req.session_id, req.message, formatted["reply"])
            return _build_response(reply=formatted["reply"], picks=picks, intent=intent_res.intent.value, t0=t0)

        if kind == "similar":
            if not session.last_picks:
                reply = "Which movie or series should I find similar titles to? Try 'More like Drishyam'."
                return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)
            seed_title = session.last_picks[0]["title"]
            sim_filters = QueryFilters(vibe_query=f"more like {seed_title}", more_like_title=seed_title)
            retrieval = retrieve_recommendations(
                req.message,
                top_k=5,
                exclude_ids=session.shown_ids,
                filters_override=sim_filters,
            )
            allowed_ids = {p["title_id"] for p in retrieval.get("picks", [])}
            resp = format_recommendation_response(req.message, retrieval)
            picks = validate_output_picks(resp["picks"], allowed_ids)
            SESSION_STORE.record_turn(req.session_id, req.message, resp["reply"], picks=picks, filters=sim_filters)
            return _build_response(
                reply=resp["reply"],
                picks=picks,
                intent=intent_res.intent.value,
                t0=t0,
                relax_suggestions=resp.get("relax_suggestions"),
            )

        if kind == "more":
            if not session.last_filters:
                reply = "Tell me what kind of movie or series you want first, and I can show you more picks!"
                return _build_response(reply=reply, picks=[], intent=intent_res.intent.value, t0=t0)
            retrieval = retrieve_recommendations(
                session.last_query or req.message,
                top_k=5,
                exclude_ids=session.shown_ids,
                filters_override=session.last_filters,
            )
            allowed_ids = {p["title_id"] for p in retrieval.get("picks", [])}
            resp = format_recommendation_response(session.last_query or req.message, retrieval)
            picks = validate_output_picks(resp["picks"], allowed_ids)
            SESSION_STORE.record_turn(req.session_id, req.message, resp["reply"], picks=picks, filters=session.last_filters)
            return _build_response(
                reply=resp["reply"],
                picks=picks,
                intent=intent_res.intent.value,
                t0=t0,
                relax_suggestions=resp.get("relax_suggestions"),
            )

        if kind == "refine" and session.last_filters:
            merged = merge_filters(session.last_filters, parse_query_filters(req.message))
            retrieval = retrieve_recommendations(
                req.message,
                top_k=5,
                exclude_ids=session.shown_ids,
                filters_override=merged,
            )
            allowed_ids = {p["title_id"] for p in retrieval.get("picks", [])}
            resp = format_recommendation_response(req.message, retrieval)
            picks = validate_output_picks(resp["picks"], allowed_ids)
            SESSION_STORE.record_turn(req.session_id, req.message, resp["reply"], picks=picks, filters=merged)
            return _build_response(
                reply=resp["reply"],
                picks=picks,
                intent=intent_res.intent.value,
                t0=t0,
                relax_suggestions=resp.get("relax_suggestions"),
            )

    # Default: SIMILAR_MOVIES or MOVIE_RECOMMENDATION
    retrieval = retrieve_recommendations(
        req.message,
        top_k=5,
        exclude_ids=session.shown_ids,
    )
    allowed_ids = {p["title_id"] for p in retrieval.get("picks", [])}
    resp = format_recommendation_response(req.message, retrieval)
    picks = validate_output_picks(resp["picks"], allowed_ids)
    SESSION_STORE.record_turn(
        req.session_id,
        req.message,
        resp["reply"],
        picks=picks,
        filters=retrieval.get("filters"),
    )
    return _build_response(
        reply=resp["reply"],
        picks=picks,
        intent=intent_res.intent.value,
        t0=t0,
        relax_suggestions=resp.get("relax_suggestions"),
    )
