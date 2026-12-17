"""The details popup, with a fake TMDB so no test touches the network."""

import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.movie_details import best_trailer
from app.tmdb import TmdbClient

from test_api import AUTH, MOVIES, RATINGS, TOKEN

NETFLIX = {"provider_name": "Netflix", "logo_path": "/netflix.jpg", "display_priority": 1}
TUBI = {"provider_name": "Tubi", "logo_path": "/../evil.png", "display_priority": 2}
APPLE = {"provider_name": "Apple TV", "logo_path": "/apple.png", "display_priority": 3}
LIVE = {
    "overview": "A live description.",
    "runtime": 101,
    "credits": {
        "cast": [
            {"name": "Second", "order": 1, "character": "", "profile_path": None},
            {"name": "Lead", "order": 0, "character": "Hero", "profile_path": "/lead.jpg"},
        ],
        "crew": [{"name": "Boss", "job": "Director"}, {"name": "Pen", "job": "Writer"}],
    },
    "watch/providers": {
        "results": {
            "US": {
                "link": "https://www.themoviedb.org/movie/77/watch?locale=US",
                "flatrate": [NETFLIX],
                "ads": [TUBI],
                "rent": [APPLE, NETFLIX, APPLE],
            },
            "GB": {"link": "https://evil.example/", "buy": [APPLE]},
            "FR": {"link": "https://www.themoviedb.org/movie/77/watch?locale=FR"},
        }
    },
}


class FakeTmdb(TmdbClient):
    def __init__(self, answer, key="key"):
        super().__init__(key)
        self.answer = answer
        self.paths = []

    def _fetch(self, path):
        self.paths.append(path)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def open_app(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "links.csv").write_text("movieId,imdbId,tmdbId\n1,01,77\n2,02,\n3,03,78.0\n")
    saved = {"movieId": "1", "overview": "A saved description.", "cast": ["Saved Actor"]}
    (tmp_path / "tmdb_details.jsonl").write_text(json.dumps(saved))

    def start(tmdb):
        return TestClient(
            create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None, tmdb=tmdb)
        )

    return start


def test_full_details(open_app):
    tmdb = FakeTmdb(LIVE)
    with open_app(tmdb) as client:
        body = client.get("/movies/1/details?country=US", headers=AUTH).json()
    assert len(tmdb.paths) == 1
    assert tmdb.paths[0].startswith("movie/77?append_to_response=credits,videos,watch/providers")
    assert body["movie"]["title"] == "Space One"
    assert body["overview"] == "A live description."
    assert body["runtime"] == 101 and body["directors"] == ["Boss"]
    assert body["cast"] == [
        {"name": "Lead", "character": "Hero", "photoUrl": "https://image.tmdb.org/t/p/w185/lead.jpg"},
        {"name": "Second"},
    ]
    assert body["ratingCount"] == 6
    similar = [movie["id"] for movie in body["similar"]]
    assert similar[0] == "4" and "1" not in similar
    assert body["watchStatus"] == "available"
    assert body["countries"] == ["GB", "US"]  # France has a page but no services
    assert body["watch"]["stream"][0]["logoUrl"] == "https://image.tmdb.org/t/p/w92/netflix.jpg"
    assert body["watch"]["free"] == [{"name": "Tubi"}]  # the odd logo path is dropped
    assert [p["name"] for p in body["watch"]["rent"]] == ["Netflix", "Apple TV"]


def video(key, **extra):
    base = {"site": "YouTube", "type": "Trailer", "iso_639_1": "en", "official": True}
    return {"key": key.ljust(11, "x"), **base, **extra}


def test_best_trailer():
    official = video("official")
    fan, french = video("fan", official=False), video("french", iso_639_1="fr")
    teaser = video("teaser", type="Teaser")
    assert best_trailer([teaser, french, fan, official]) == official["key"]
    assert best_trailer([teaser, french]) == french["key"]
    assert best_trailer([teaser]) == teaser["key"]
    rerun = video("rerun", name="25th Anniversary Trailer", published_at="2010-01-01")
    later = video("later", name="New Trailer", published_at="2023-05-08")
    first = video("first", name="Official Trailer", published_at="2022-12-19")
    assert best_trailer([rerun, later, first]) == first["key"]
    assert best_trailer([rerun, teaser]) == rerun["key"]  # still better than a teaser
    unusable = [
        video("clip", type="Clip"), video("vimeo", site="Vimeo"), {**official, "key": "a/../b?c=d"}
    ]
    assert best_trailer(unusable) is None and best_trailer(None) is None


def test_trailer_reaches_the_popup(open_app):
    with open_app(FakeTmdb({**LIVE, "videos": {"results": [video("official")]}})) as client:
        assert client.get("/movies/1/details", headers=AUTH).json()["trailerKey"] == "officialxxx"
    with open_app(FakeTmdb(LIVE)) as client:
        assert "trailerKey" not in client.get("/movies/1/details", headers=AUTH).json()


def test_countries_differ_and_share_one_lookup(open_app):
    tmdb = FakeTmdb(LIVE)
    with open_app(tmdb) as client:
        uk = client.get("/movies/1/details?country=GB", headers=AUTH).json()
        france = client.get("/movies/1/details?country=FR", headers=AUTH).json()
    assert [p["name"] for p in uk["watch"]["buy"]] == ["Apple TV"]
    assert "link" not in uk["watch"]  # only links to TMDB are passed on
    assert france["watchStatus"] == "none" and "watch" not in france
    assert len(tmdb.paths) == 1


@pytest.mark.parametrize(
    "tmdb", [FakeTmdb(urllib.error.URLError("secret-address")), FakeTmdb(LIVE, key="")]
)
def test_saved_details_when_tmdb_cannot_help(open_app, tmdb, caplog):
    with open_app(tmdb) as client:
        body = client.get("/movies/1/details", headers=AUTH).json()
        client.get("/movies/1/details", headers=AUTH)
    assert body["overview"] == "A saved description."
    assert body["cast"] == [{"name": "Saved Actor"}]
    assert body["watchStatus"] == "unavailable"
    assert "secret-address" not in caplog.text
    assert len(tmdb.paths) == (2 if tmdb.key else 0)  # failures are tried again


def test_film_without_a_tmdb_id(open_app):
    tmdb = FakeTmdb(LIVE)
    with open_app(tmdb) as client:
        assert client.get("/movies/2/details", headers=AUTH).json()["watchStatus"] == "unavailable"
        client.get("/movies/3/details", headers=AUTH)
    assert len(tmdb.paths) == 1 and tmdb.paths[0].startswith("movie/78?")


def test_bad_requests(open_app):
    with open_app(FakeTmdb(LIVE)) as client:
        assert client.get("/movies/1/details").status_code == 401
        assert client.get("/movies/999/details", headers=AUTH).status_code == 404
        for country in ("us", "USA", ""):
            url = f"/movies/1/details?country={country}"
            assert client.get(url, headers=AUTH).status_code == 422
