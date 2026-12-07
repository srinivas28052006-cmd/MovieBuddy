"""Accuracy, intent detection, dataset grounding, and conversation memory tests (20+ queries)."""

from fastapi.testclient import TestClient
import pytest

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.get("/health")
        yield c


def test_personal_info_never_matches_your_name(client):
    for q in ("What is my name?", "Who am I?", "Do you know my age?", "What's my name"):
        resp = client.post("/api/chat", json={"message": q, "session_id": "s_personal"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == "personal_info"
        assert body["picks"] == []
        assert "personal information" in body["reply"].lower()


def test_general_conversation_queries(client):
    for q in ("Hello", "How are you?", "Thanks!", "What can you do?"):
        resp = client.post("/api/chat", json={"message": q, "session_id": "s_greet"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == "general_conversation"
        assert body["picks"] == []


def test_unclear_queries_ask_clarification(client):
    for q in ("suggest", "good", "??"):
        resp = client.post("/api/chat", json={"message": q, "session_id": "s_unclear"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] in {"clarification_needed", "guardrail"}
        assert body["picks"] == []


def test_movie_details_grounded_and_missing(client):
    r1 = client.post("/api/chat", json={"message": "Tell me about Iron Man", "session_id": "s_det"})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["intent"] == "movie_details"
    assert len(b1["picks"]) == 1
    assert b1["picks"][0]["title"] == "Iron Man"
    assert b1["picks"][0]["release_year"] == 2008
    assert b1["picks"][0]["rating"] == 7.7

    r2 = client.post("/api/chat", json={"message": "What is the rating of Rorschach?", "session_id": "s_det"})
    assert "6.8/10" in r2.json()["reply"]

    r3 = client.post("/api/chat", json={"message": "Who directed Iron Man?", "session_id": "s_det"})
    assert "Jon Favreau" in r3.json()["reply"]

    r4 = client.post("/api/chat", json={"message": "Where can I watch Chamatkar?", "session_id": "s_det"})
    assert "Netflix" in r4.json()["reply"]

    r5 = client.post("/api/chat", json={"message": "Tell me about NonExistentTitle9999", "session_id": "s_det"})
    b5 = r5.json()
    assert b5["intent"] == "movie_details"
    assert b5["picks"] == []
    assert "not in Movie Buddy's 3,000-title dataset" in b5["reply"]


def test_standalone_after_2020_and_recommendations(client):
    r1 = client.post("/api/chat", json={"message": "Show movies released after 2020", "session_id": "s_yr"})
    b1 = r1.json()
    assert b1["intent"] == "movie_recommendation"
    assert 1 <= len(b1["picks"]) <= 5
    assert all(p["release_year"] > 2020 for p in b1["picks"])

    r2 = client.post("/api/chat", json={"message": "More like Rorschach", "session_id": "s_sim"})
    b2 = r2.json()
    assert b2["intent"] == "similar_movies"
    assert 1 <= len(b2["picks"]) <= 5
    assert all(p["title_id"] != "m_950284" for p in b2["picks"])


def test_conversation_memory_and_follow_ups(client):
    sid = "s_mem_flow"

    # Turn 1: initial recommendation
    t1 = client.post("/api/chat", json={"message": "Light Hindi comedy movie", "session_id": sid}).json()
    assert t1["intent"] == "movie_recommendation"
    assert 1 <= len(t1["picks"]) <= 5
    ids_1 = {p["title_id"] for p in t1["picks"]}

    # Turn 2: "Show me more" -> must not repeat Turn 1
    t2 = client.post("/api/chat", json={"message": "Show me more", "session_id": sid}).json()
    assert t2["intent"] == "follow_up"
    assert 1 <= len(t2["picks"]) <= 5
    ids_2 = {p["title_id"] for p in t2["picks"]}
    assert ids_1.isdisjoint(ids_2)

    # Turn 3: "What about its rating?" -> grounded in Turn 2's first pick
    t3 = client.post("/api/chat", json={"message": "What about its rating?", "session_id": sid}).json()
    assert t3["intent"] == "follow_up"
    assert t2["picks"][0]["title"] in t3["reply"]

    # Turn 4: "Where can I watch it?"
    t4 = client.post("/api/chat", json={"message": "Where can I watch it?", "session_id": sid}).json()
    assert t4["intent"] == "follow_up"
    assert t2["picks"][0]["title"] in t4["reply"]

    # Turn 5: "Similar movies"
    t5 = client.post("/api/chat", json={"message": "Similar movies", "session_id": sid}).json()
    assert t5["intent"] == "follow_up"
    assert 1 <= len(t5["picks"]) <= 5
    ids_5 = {p["title_id"] for p in t5["picks"]}
    assert ids_5.isdisjoint(ids_1 | ids_2)

    # Turn 6: "Give me Kannada movies"
    t6 = client.post("/api/chat", json={"message": "Give me Kannada movies", "session_id": sid}).json()
    assert t6["intent"] == "follow_up"
    assert 1 <= len(t6["picks"]) <= 5
    assert all(p["language"] == "Kannada" for p in t6["picks"])

    # Turn 7: "Show movies released after 2020"
    t7 = client.post("/api/chat", json={"message": "Show movies released after 2020", "session_id": sid}).json()
    assert t7["intent"] == "follow_up"
    assert 1 <= len(t7["picks"]) <= 5
    assert all(p["release_year"] > 2020 for p in t7["picks"])
