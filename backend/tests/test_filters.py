"""Several chosen films, filters and typo-tolerant search, on a tiny catalog."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_api import AUTH, MOVIES, RATINGS, TAGS, TOKEN, recommend


@pytest.fixture
def client(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS + "9,5,4,0\n")
    (tmp_path / "tags.csv").write_text(TAGS)
    (tmp_path / "titles.csv").write_text(
        "movieId,title,originalTitle\n4,Crazy Love: Endgame,Amour Fou\n"
    )
    (tmp_path / "tmdb_details.jsonl").write_text(
        "\n".join(
            json.dumps({"movieId": str(film), "overview": "A film.", "runtime": minutes})
            for film, minutes in ((1, 100), (2, 80), (3, 150))
        )
    )
    np.savez(
        tmp_path / "watch.npz",
        films=np.array(["1", "2", "3", "gone"]),
        film=np.array([1, 2, 1, 3]),
        country=np.array([0, 0, 1, 0]),
        service=np.array([0, 1, 1, 0]),
        countries=np.array(["GB", "US"]),
        services=np.array(["Netflix", "Max"]),
        logos=np.array(["/n.jpg", ""]),
        checked=np.array("2026-12-17"),
    )
    with TestClient(create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None)) as test_client:
        yield test_client


def picks(client, seeds=("1",), **filters):
    response = recommend(
        client, seedMovieIds=list(seeds), method="content_based", limit=12, filters=filters
    )
    assert response.status_code == 200
    return {item["movie"]["id"] for item in response.json()["items"]}


def test_each_filter(client):
    assert picks(client) == {"2", "3", "5"}
    assert picks(client, genres=["Drama", "Romance"]) == {"3"}
    assert picks(client, yearFrom=2003) == {"3", "5"}
    assert picks(client, yearTo=2002) == {"2"}
    assert picks(client, maxRuntime=90) == {"2"}  # film 5 has no known length
    assert picks(client, country="GB", services=["Netflix"]) == {"2"}
    assert picks(client, country="GB", services=["Netflix", "Max"]) == {"2", "3"}
    assert picks(client, country="US", services=["Max"]) == {"2"}


def test_filters_combine_and_can_leave_nothing(client):
    assert picks(client, yearFrom=2003, country="GB", services=["Max"]) == {"3"}
    assert picks(client, yearFrom=2003, maxRuntime=90) == set()
    assert picks(client, country="FR", services=["Netflix"]) == set()
    assert picks(client, country="GB", services=["No Such Service"]) == set()


def test_service_is_the_first_reason(client):
    body = recommend(
        client, seedMovieIds=["1"], method="hybrid",
        filters={"country": "GB", "services": ["Netflix"]},
    ).json()
    assert body["items"][0]["reasons"][0] == "On Netflix"


@pytest.mark.parametrize(
    "filters", [{"country": "gb"}, {"yearFrom": 1}, {"maxRuntime": 0}, {"genres": ["x"] * 21}]
)
def test_bad_filters_are_rejected(client, filters):
    response = recommend(client, seedMovieIds=["1"], method="hybrid", filters=filters)
    assert response.status_code == 422


def test_services_per_country(client):
    body = client.get("/services?country=GB", headers=AUTH).json()
    assert body["countries"] == ["GB", "US"] and body["checked"] == "2026-12-17"
    assert {s["name"]: s["films"] for s in body["services"]} == {"Netflix": 1, "Max": 1}
    assert client.get("/services?country=FR", headers=AUTH).json()["services"] == []
    assert client.get("/services?country=GB").status_code == 401


def test_several_films(client):
    assert picks(client, seeds=("1", "2")) == {"3", "5"}
    body = recommend(client, seedMovieIds=["4", "1"], method="content_based").json()
    assert [movie["id"] for movie in body["seedMovies"]] == ["4", "1"]
    assert body["items"][0]["reasons"][0].endswith("as Space One: Sci-fi, Adventure")
    for seeds in ([], ["1", "1"], ["1", "2", "3", "4"]):
        assert recommend(client, seedMovieIds=seeds, method="hybrid").status_code == 422
    assert recommend(client, seedMovieIds=["1", "99"], method="hybrid").status_code == 404


@pytest.mark.parametrize(
    ("query", "found", "fuzzy"),
    [
        ("spcae one", "1", True),
        ("lonley planet", "5", True),
        ("spaceone", "1", False),
        ("love story", "4", False),  # the old title
        ("amour fou", "4", False),  # the original one
        ("crazy love endgame", "4", False),  # without the colon
        ("xzqwv", None, False),
    ],
)
def test_search_forgives(client, query, found, fuzzy):
    body = client.get("/movies", params={"q": query}, headers=AUTH).json()
    assert (body["items"][0]["id"] if body["items"] else None) == found
    assert body["fuzzy"] is fuzzy
    assert len({movie["id"] for movie in body["items"]}) == len(body["items"])
