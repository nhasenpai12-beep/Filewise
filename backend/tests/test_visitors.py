"""What visitors save: private to them, limited, and gone when they ask."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import visitors
from app.main import create_app
from app.visitors import VisitorStore
from tests.test_api import AUTH, MOVIES, RATINGS, TAGS, TOKEN, recommend

ANN, BEN = ({**AUTH, "X-Visitor": letter * 43} for letter in "AB")


@pytest.fixture
def client(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "tags.csv").write_text(TAGS)
    app = create_app(
        tmp_path, token=TOKEN, min_ratings=1, embedder=None, visitor_db=tmp_path / "v" / "v.db"
    )
    with TestClient(app) as test_client:
        yield test_client


def saved(client, who):
    body = client.get("/me", headers=who).json()
    return (
        {item["movie"]["id"]: item["rating"] for item in body["ratings"]},
        [movie["id"] for movie in body["watchlist"]],
    )


def test_save_change_and_remove(client):
    assert saved(client, ANN) == ({}, [])
    assert client.put("/me/ratings/1", json={"rating": 5}, headers=ANN).status_code == 204
    client.put("/me/ratings/1", json={"rating": 2}, headers=ANN)
    client.put("/me/watchlist/2", headers=ANN)
    client.put("/me/watchlist/3", headers=ANN)
    assert client.put("/me/watchlist/3", headers=ANN).status_code == 204
    assert saved(client, ANN) == ({"1": 2}, ["3", "2"])  # newest first
    client.delete("/me/ratings/1", headers=ANN)
    client.delete("/me/watchlist/3", headers=ANN)
    assert saved(client, ANN) == ({}, ["2"])


def test_visitors_never_see_or_delete_each_others_films(client):
    for who, stars in ((ANN, 5), (BEN, 1)):
        client.put("/me/ratings/1", json={"rating": stars}, headers=who)
    assert saved(client, ANN) == ({"1": 5}, []) and saved(client, BEN) == ({"1": 1}, [])
    assert client.delete("/me", headers=BEN).status_code == 204
    assert saved(client, BEN) == ({}, []) and saved(client, ANN) == ({"1": 5}, [])


def test_import_keeps_newer_ratings_and_skips_unknown_films(client):
    client.put("/me/ratings/1", json={"rating": 5}, headers=ANN)
    old = [{"movieId": film, "rating": 3} for film in ("1", "2", "404")]
    body = client.post("/me/ratings", json={"ratings": old}, headers=ANN).json()
    assert {r["movie"]["id"]: r["rating"] for r in body["ratings"]} == {"1": 5, "2": 3}


def test_hidden_films_are_saved_and_never_recommended(client):
    client.put("/me/hidden/2", headers=ANN)
    client.put("/me/watchlist/3", headers=ANN)
    body = client.get("/me", headers=ANN).json()
    assert [movie["id"] for movie in body["hidden"]] == ["2"]
    assert [movie["id"] for movie in body["watchlist"]] == ["3"]

    def picks(**extra):
        reply = recommend(client, seedMovieIds=["1"], method="content_based", limit=12, **extra)
        return {item["movie"]["id"] for item in reply.json()["items"]}

    assert "2" in picks()
    assert "2" not in picks(hiddenMovieIds=["2", "404"])

    client.delete("/me/hidden/2", headers=ANN)
    assert client.get("/me", headers=ANN).json()["hidden"] == []
    assert client.put("/me/secrets/2", headers=ANN).status_code == 422


def test_bad_requests(client):
    assert client.get("/me", headers=AUTH).status_code == 422
    assert client.get("/me", headers={**AUTH, "X-Visitor": "short"}).status_code == 422
    assert client.get("/me", headers={"X-Visitor": "A" * 43}).status_code == 401
    assert client.put("/me/ratings/1", json={"rating": 6}, headers=ANN).status_code == 422
    assert client.put("/me/ratings/404", json={"rating": 4}, headers=ANN).status_code == 404
    assert client.put("/me/watchlist/404", headers=ANN).status_code == 404


def test_a_full_list_changes_nothing(client, monkeypatch):
    monkeypatch.setattr(visitors, "MAX_SAVED", 2)
    for film in "12":
        client.put(f"/me/watchlist/{film}", headers=ANN)
    assert client.put("/me/watchlist/3", headers=ANN).status_code == 409
    assert set(saved(client, ANN)[1]) == {"1", "2"}


def test_database_survives_a_restart_and_holds_no_visitor_id(tmp_path, monkeypatch):
    path = tmp_path / "v.db"
    store = VisitorStore(path)
    store.rate("secret-id", {"1": 4})
    store.close()
    store = VisitorStore(path)
    assert store.saved("secret-id") == ({"1": 4}, [], [])
    store.close()
    assert b"secret-id" not in path.read_bytes()

    monkeypatch.setattr(visitors, "KEEP_SECONDS", -10)  # as if a year went by
    VisitorStore(path).close()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM ratings").fetchone() == (0,)
    db.close()
