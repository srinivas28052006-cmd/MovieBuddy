"""Tests for strict negative / missing-value dataset filtering."""

from fastapi.testclient import TestClient
import pytest

from app.main import app
from src.retriever import is_missing_value, load_display_index


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.get("/health")
        yield c


def test_is_missing_value_handles_null_empty_whitespace():
    assert is_missing_value(None) is True
    assert is_missing_value("") is True
    assert is_missing_value("   \t\n  ") is True
    assert is_missing_value([]) is True
    assert is_missing_value("Unknown", field_name="certification_in") is True
    assert is_missing_value("Iron Man") is False
    assert is_missing_value(0) is False


def test_movies_without_titles_returns_empty_and_no_substitution(client):
    for q in ("Show me a movie without a title", "Show movies without titles."):
        resp = client.post("/api/chat", json={"message": q, "session_id": "s_miss_title"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == "missing_field_query"
        assert body["picks"] == []
        assert "no movies" in body["reply"].lower()


def test_movies_without_ratings_returns_exact_dataset_matches(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies without ratings.", "session_id": "s_miss_rating"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "missing_field_query"
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert p["rating"] is None
        assert is_missing_value(index[p["title_id"]].get("rating"))


def test_movies_without_release_years_or_dates_returns_empty(client):
    for q in ("Show movies without release years.", "Show movies without release dates."):
        resp = client.post("/api/chat", json={"message": q, "session_id": "s_miss_year"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == "missing_field_query"
        assert body["picks"] == []
        assert "no movies" in body["reply"].lower()


def test_movies_without_directors_returns_exact_dataset_matches(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies without directors.", "session_id": "s_miss_dir"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "missing_field_query"
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert is_missing_value(p.get("director_or_creator"))
        assert is_missing_value(index[p["title_id"]].get("director_or_creator"))


def test_movies_without_genres_returns_exact_dataset_matches(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies without genres.", "session_id": "s_miss_genre"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "missing_field_query"
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert is_missing_value(p.get("genres"))
        assert is_missing_value(index[p["title_id"]].get("genres"))


def test_content_avoidance_still_routes_to_recommendations(client):
    resp = client.post(
        "/api/chat",
        json={"message": "Family thriller, safe to watch with parents, no gore", "session_id": "s_gore"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "movie_recommendation"
    assert 1 <= len(body["picks"]) <= 5
