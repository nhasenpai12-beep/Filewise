"""API tests on a tiny hand-made dataset, so results are predictable."""

import pytest
from fastapi.testclient import TestClient

from app.data import clean_title
from app.main import create_app

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

MOVIES = """movieId,title,genres
1,Space One (2001),Sci-Fi|Adventure
2,"Space Two, The (2002)",Sci-Fi|Adventure|IMAX
3,Space Drama (2003),Sci-Fi|Drama
4,Love Story (2004),Romance|Comedy
5,Lonely Planet (2005),Sci-Fi
"""
# Users 1-4 love movies 1 and 4 and dislike 2; users 5-6 love 2 and 3.
RATINGS = "userId,movieId,rating,timestamp\n" + "".join(
    f"{user},{movie},{stars},0\n"
    for user in range(1, 5)
    for movie, stars in ((1, 5), (4, 5), (2, 2))
) + "".join(
    f"{user},{movie},{stars},0\n"
    for user in range(5, 7)
    for movie, stars in ((2, 5), (3, 5), (1, 2))
)
TAGS = """userId,movieId,tag,timestamp
1,1,Space,0
1,2,space,0
"""


@pytest.fixture
def client(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "tags.csv").write_text(TAGS)
    with TestClient(create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None)) as test_client:
        yield test_client


def recommend(client, **body):
    return client.post("/recommendations", json=body, headers=AUTH)


def test_clean_title():
    assert clean_title("Matrix, The (1999)") == ("The Matrix", 1999)
    assert clean_title("Toy Story (1995)") == ("Toy Story", 1995)
    assert clean_title("No Year") == ("No Year", None)


def test_token_is_required(client):
    assert client.get("/health").status_code == 200
    assert client.get("/movies?q=space").status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert client.get("/movies?q=space", headers=wrong).status_code == 401
    assert client.get("/movies?q=space", headers=AUTH).status_code == 200


def test_search_ranks_title_starts_first(client):
    items = client.get("/movies?q=space", headers=AUTH).json()["items"]
    assert [m["title"] for m in items] == [
        "Space One",
        "Space Drama",
        "The Space Two",
    ]
    assert items[2]["genres"] == ["Sci-Fi", "Adventure"]  # IMAX dropped
    assert "backdropUrl" not in items[0]  # empty fields are left out


def test_content_based_shares_genres_and_tags(client):
    body = recommend(client, seedMovieIds=["1"], method="content_based").json()
    assert body["appliedMethod"] == "content_based"
    assert "fallbackReason" not in body
    top = body["items"][0]
    assert top["movie"]["id"] == "2"
    assert top["reasons"] == [
        "Same genres: Sci-fi, Adventure",
        "Tagged “space”",
        "Rated 3.0★ by 6 viewers",
    ]
    assert all(item["movie"]["id"] != "1" for item in body["items"])


def test_collaborative_follows_viewers_not_genres(client):
    body = recommend(client, seedMovieIds=["1"], method="collaborative").json()
    assert body["appliedMethod"] == "collaborative"
    # Love Story shares no genre with Space One, but its viewers loved both.
    assert body["items"][0]["movie"]["id"] == "4"
    # Only 4 fans saw it: too few to quote a percentage.
    assert body["items"][0]["reasons"] == [
        "Popular with Space One fans",
        "Rated 5.0★ by 4 viewers",
    ]


def test_fan_percentage_when_enough_fans(client, monkeypatch):
    monkeypatch.setattr("app.recommenders.knn.MIN_FANS", 4)
    body = recommend(client, seedMovieIds=["1"], method="collaborative").json()
    assert body["items"][0]["reasons"][0] == "100% of Space One fans rated it 4★+"


def test_up_to_twelve_results(client):
    assert recommend(client, seedMovieIds=["1"], method="content_based", limit=12).status_code == 200


def test_unrated_seed_falls_back_with_reason(client):
    body = recommend(client, seedMovieIds=["5"], method="collaborative").json()
    assert body["requestedMethod"] == "collaborative"
    assert body["appliedMethod"] == "content_based"
    assert body["fallbackReason"]


def test_rated_movies_are_excluded(client):
    body = recommend(
        client,
        seedMovieIds=["1"],
        method="hybrid",
        ratings=[{"movieId": "2", "rating": 4}],
    ).json()
    ids = [item["movie"]["id"] for item in body["items"]]
    assert "1" not in ids and "2" not in ids
    assert [item["rank"] for item in body["items"]] == list(range(1, len(ids) + 1))
    assert all(item["reasons"] for item in body["items"])


def test_invalid_requests_are_rejected(client):
    duplicate = [{"movieId": "2", "rating": 4}, {"movieId": "2", "rating": 5}]
    assert recommend(client, seedMovieIds=["1"], method="hybrid", ratings=duplicate).status_code == 422
    assert recommend(client, seedMovieIds=["1"], method="hybrid", limit=13).status_code == 422
    assert recommend(client, seedMovieIds=["1"], method="magic").status_code == 422
    bad_stars = [{"movieId": "2", "rating": 6}]
    assert recommend(client, seedMovieIds=["1"], method="hybrid", ratings=bad_stars).status_code == 422
    assert recommend(client, seedMovieIds=["999"], method="hybrid").status_code == 404


def test_tmdb_images_become_urls(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "tmdb_images.csv").write_text(
        "movieId,posterPath,backdropPath\n"
        "1,/poster1.jpg,/back1.jpg\n"
        "2,,\n"
        '3,"/../evil.jpg",https://evil.example/x.jpg\n'
    )
    with TestClient(create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None)) as client:
        items = {m["id"]: m for m in client.get("/movies?q=space", headers=AUTH).json()["items"]}
    assert items["1"]["posterUrl"] == "https://image.tmdb.org/t/p/w342/poster1.jpg"
    assert items["1"]["backdropUrl"] == "https://image.tmdb.org/t/p/w1280/back1.jpg"
    assert "posterUrl" not in items["2"]  # TMDB had no image
    assert "posterUrl" not in items["3"] and "backdropUrl" not in items["3"]  # rejected


@pytest.fixture
def recommender(tmp_path):
    from app.data import load_dataset
    from app.recommenders.hybrid import Recommender

    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    return Recommender(load_dataset(tmp_path), min_ratings=1)


def test_pair_counts(recommender):
    from app.recommenders.taste import count_pairs

    data = recommender.data
    counts = count_pairs(data.user_idx, data.item_idx, data.rating, len(data.movies), batch=4)
    assert counts["rated"][0, 1] == 6  # everyone rated Space One and The Space Two
    assert counts["liked"][0, 1] == 0  # nobody liked both
    assert counts["liked_rated"][0, 1] == 4  # Space One's 4 fans all rated Space Two


def test_knn_links_movies_liked_by_the_same_people(recommender):
    votes = recommender.knn.score([0]).scores  # Space One
    assert votes[3] > 0  # Love Story: same fans
    assert votes[0] == votes[1] == votes[2] == 0  # not itself, nor films its fans disliked
    assert recommender.knn.score([4]) is None  # Lonely Planet: nobody rated it


def test_ease_matches_the_textbook_formula(recommender):
    import numpy as np
    from app.recommenders.ease import L2_PER_VIEWER, LIKED_WEIGHT, fit_ease

    rated = np.array([[6, 4, 1], [4, 5, 2], [1, 2, 3]], np.float32)
    liked = np.array([[3, 2, 0], [2, 4, 1], [0, 1, 2]], np.float32)
    gram = (rated + LIKED_WEIGHT * liked).astype(float)
    extra = 1 + L2_PER_VIEWER * 10 + np.diag(gram)  # denoise=0.5 adds the diagonal once
    inverse = np.linalg.inv(gram + np.diag(extra))
    expected = -inverse / np.diag(inverse)
    np.fill_diagonal(expected, 0)
    for block in (2, 10):  # working in blocks must not change the answer
        np.testing.assert_allclose(fit_ease(rated, liked, 10, 0.5, block), expected, atol=1e-5)
    assert recommender.ease_few.because([0], 3) == 0


def test_mix_shifts_smoothly_with_ratings():
    from app.recommenders.hybrid import MANY_RATINGS, newcomer_share

    assert newcomer_share(0) == 1
    assert 0 < newcomer_share(MANY_RATINGS // 2) < 1
    assert newcomer_share(MANY_RATINGS) == newcomer_share(500) == 0


def test_only_the_strongest_links_are_kept():
    import numpy as np
    from app.recommenders.taste import strongest

    kept = strongest(np.array([[0, 5, -9, 1], [2, 0, 1, 3]], np.float32), links=2)
    assert kept.toarray().tolist() == [[0, 5, -9, 0], [2, 0, 0, 3]]


def test_trained_model_gives_the_same_answers_after_saving(recommender, tmp_path):
    from app.recommenders.hybrid import Recommender
    from app.recommenders.taste import TasteModel, count_pairs, fit_taste

    data = recommender.data
    counts = count_pairs(data.user_idx, data.item_idx, data.rating, len(data.movies))
    fit_taste(counts, data.n_users).save(tmp_path / "model.npz")
    loaded = Recommender(data, 1, TasteModel.load(tmp_path / "model.npz"))
    for seed in range(4):
        ratings = [((seed + 1) % 4, 5.0)]
        assert loaded.rank(seed, ratings, "hybrid", 5).rows == recommender.rank(seed, ratings, "hybrid", 5).rows


def test_being_famous_is_not_enough(tmp_path):
    """Two groups with opposite tastes; everyone has also seen, but not loved, one famous film."""
    titles = {1: "Horror One", 2: "Horror Two", 3: "Romance One", 4: "Romance Two", 5: "Blockbuster"}
    (tmp_path / "movies.csv").write_text(
        "movieId,title,genres\n" + "".join(f"{i},{t} (2000),Drama\n" for i, t in titles.items())
    )
    rows = []
    for user in range(1, 41):
        loves, hates = ((1, 2), (3, 4)) if user <= 20 else ((3, 4), (1, 2))
        rows += [(user, loves[0], 5), (user, hates[0], 1), (user, 5, 3)]
        if user % 4 == 1:  # the matching films are rated by far fewer people
            rows += [(user, loves[1], 5), (user, hates[1], 1)]
    (tmp_path / "ratings.csv").write_text(
        "userId,movieId,rating,timestamp\n" + "".join(f"{u},{m},{r},0\n" for u, m, r in rows)
    )
    with TestClient(create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None)) as client:
        for seed, match in (("1", "2"), ("3", "4")):
            body = recommend(client, seedMovieIds=[seed], method="hybrid").json()
            assert body["items"][0]["movie"]["id"] == match
