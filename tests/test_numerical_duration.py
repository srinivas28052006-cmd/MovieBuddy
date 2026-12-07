"""Tests for strict numerical duration extraction and filtering."""

from fastapi.testclient import TestClient
import pytest

from app.main import app
from src.retriever import load_display_index, parse_query_filters


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.get("/health")
        yield c


def test_parse_all_duration_operators_and_units():
    f1 = parse_query_filters("Give me a movie with 500 hours duration.")
    assert f1.exact_runtime_min == 30000

    f2 = parse_query_filters("Show movies with exactly 120 minutes.")
    assert f2.exact_runtime_min == 120

    f3 = parse_query_filters("Show movies longer than 180 minutes.")
    assert f3.min_runtime_min == 180 and f3.min_runtime_inclusive is False

    f4 = parse_query_filters("Show movies shorter than 60 minutes.")
    assert f4.max_runtime_min == 60 and f4.max_runtime_inclusive is False

    f5 = parse_query_filters("Show movies between 90 and 120 minutes.")
    assert f5.min_runtime_min == 90 and f5.min_runtime_inclusive is True
    assert f5.max_runtime_min == 120 and f5.max_runtime_inclusive is True

    f6 = parse_query_filters("Recommend movies with a duration of 2 hours.")
    assert f6.exact_runtime_min == 120

    f7 = parse_query_filters("Show movies with more than 5 hours duration.")
    assert f7.min_runtime_min == 300 and f7.min_runtime_inclusive is False


def test_500_hours_duration_returns_zero_results(client):
    resp = client.post(
        "/api/chat",
        json={"message": "Give me a movie with 500 hours duration.", "session_id": "s_num1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["picks"] == []
    assert "nothing in the 3,000-title dataset matched" in body["reply"].lower()


def test_exactly_120_minutes(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies with exactly 120 minutes.", "session_id": "s_num2"},
    )
    body = resp.json()
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert p["runtime_min"] == 120
        assert index[p["title_id"]]["runtime_min"] == 120


def test_longer_than_180_minutes(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies longer than 180 minutes.", "session_id": "s_num3"},
    )
    body = resp.json()
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert p["runtime_min"] > 180
        assert index[p["title_id"]]["runtime_min"] > 180


def test_shorter_than_60_minutes(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies shorter than 60 minutes.", "session_id": "s_num4"},
    )
    body = resp.json()
    if body["picks"]:
        for p in body["picks"]:
            assert p["type"] == "Movie"
            assert p["runtime_min"] < 60
            assert index[p["title_id"]]["runtime_min"] < 60
    else:
        assert "nothing in the 3,000-title dataset matched" in body["reply"].lower()


def test_between_90_and_120_minutes(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies between 90 and 120 minutes.", "session_id": "s_num5"},
    )
    body = resp.json()
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert 90 <= p["runtime_min"] <= 120
        assert 90 <= index[p["title_id"]]["runtime_min"] <= 120


def test_duration_of_2_hours(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Recommend movies with a duration of 2 hours.", "session_id": "s_num6"},
    )
    body = resp.json()
    assert 1 <= len(body["picks"]) <= 5
    for p in body["picks"]:
        assert p["type"] == "Movie"
        assert p["runtime_min"] == 120
        assert index[p["title_id"]]["runtime_min"] == 120


def test_more_than_5_hours_duration(client):
    index = load_display_index()
    resp = client.post(
        "/api/chat",
        json={"message": "Show movies with more than 5 hours duration.", "session_id": "s_num7"},
    )
    body = resp.json()
    if body["picks"]:
        for p in body["picks"]:
            assert p["type"] == "Movie"
            assert p["runtime_min"] > 300
            assert index[p["title_id"]]["runtime_min"] > 300
    else:
        assert "nothing in the 3,000-title dataset matched" in body["reply"].lower()
