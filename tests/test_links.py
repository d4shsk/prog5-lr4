import pytest
import redis
from fastapi.testclient import TestClient

from url_shortener.app import app
from url_shortener.repository import make_base_code

TEST_REDIS_URL = "redis://localhost:6380/15"
TEST_BASE_URL = "http://localhost:8080"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("REDIS_URL", TEST_REDIS_URL)
    monkeypatch.setenv("BASE_URL", TEST_BASE_URL)
    helper = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        helper.flushdb()
    finally:
        helper.close()

    with TestClient(app, follow_redirects=False) as test_client:
        yield test_client


def test_create_and_get_link(client):
    response = client.post("/links", json={"url": "https://example.org/"})
    assert response.status_code == 201
    data = response.json()
    code = data["code"]
    assert code == make_base_code("https://example.org/")
    assert data["short_url"] == f"{TEST_BASE_URL}/{code}"

    found = client.get(f"/links/{code}")
    assert found.status_code == 200
    assert found.json() == {"code": code, "url": "https://example.org/"}


def test_redirect(client):
    created = client.post("/links", json={"url": "https://example.org/docs"})
    assert created.status_code == 201
    code = created.json()["code"]

    redirect = client.get(f"/{code}")
    assert redirect.status_code == 307
    assert redirect.headers["location"] == "https://example.org/docs"


@pytest.mark.parametrize("payload", [{}, {"url": "example"}])
def test_invalid_input(client, payload):
    response = client.post("/links", json=payload)
    assert response.status_code == 422


def test_unknown_code(client):
    assert client.get("/links/doesnotexist").status_code == 404
    assert client.get("/doesnotexist").status_code == 404


def test_repeat_request_returns_same_code(client):
    first = client.post("/links", json={"url": "https://example.org/repeat"})
    second = client.post("/links", json={"url": "https://example.org/repeat"})
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["code"] == second.json()["code"]


def test_collision_adds_suffix_and_preserves_existing(client):
    target_url = "https://example.org/collision-target"
    existing_url = "https://other.example.org/original"
    base_code = make_base_code(target_url)

    helper = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        helper.set(f"link:{base_code}", existing_url)
    finally:
        helper.close()

    response = client.post("/links", json={"url": target_url})
    assert response.status_code == 201
    new_code = response.json()["code"]
    assert new_code == f"{base_code}-1"

    new_entry = client.get(f"/links/{new_code}")
    assert new_entry.status_code == 200
    assert new_entry.json() == {"code": new_code, "url": target_url}

    old_entry = client.get(f"/links/{base_code}")
    assert old_entry.status_code == 200
    assert old_entry.json() == {"code": base_code, "url": existing_url}
