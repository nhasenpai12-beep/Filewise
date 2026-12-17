"""Best match must prefer a film that resembles the chosen one over a famous one."""

import numpy as np
import pytest

from app.data import load_dataset
from app.recommenders.alike import AlikeModel
from app.recommenders.hybrid import Recommender

# 0 and 1 are alike, 2 is close to neither, 3 is their opposite.
PROFILES = np.array([[1, 0], [0.98, 0.199], [0.2, 0.98], [-1, 0]], np.float32)


def test_alike_films_score_high_and_opposites_zero():
    scores = AlikeModel(PROFILES).score([0])[:, 0]
    assert scores[1] > 5 * scores[2] and scores[3] == 0


def test_several_films_get_a_column_each():
    model = AlikeModel(PROFILES)
    assert np.allclose(model.score([0, 2])[:, 1], model.score([2])[:, 0])


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "movies.csv").write_text(
        "movieId,title,genres\n1,Chosen (2000),Drama\n2,Alike (2000),Drama\n3,Famous (2000),Drama\n"
    )
    # Everyone who liked the chosen film liked the other two as well.
    (tmp_path / "ratings.csv").write_text(
        "userId,movieId,rating,timestamp\n"
        + "".join(f"{user},{film},5,0\n" for user in range(30) for film in (1, 2, 3))
        + "".join(f"{user},3,5,0\n" for user in range(30, 40))
    )
    return tmp_path


@pytest.mark.parametrize("method", ["hybrid", "content_based"])
def test_likeness_decides_between_films_with_the_same_fans(folder, method):
    np.savez(folder / "profiles.npz", profiles=np.array([[1, 0], [1, 0], [0, 1]], np.float16))
    assert Recommender(load_dataset(folder)).rank(0, [], method, 2).rows == [1, 2]


def test_profiles_must_match_the_films(folder):
    np.savez(folder / "profiles.npz", profiles=np.zeros((2, 2), np.float16))
    with pytest.raises(ValueError, match="build_profiles"):
        load_dataset(folder)


@pytest.mark.parametrize(("year", "first"), [(2010, "Fans"), (2022, "Alike")])
def test_likeness_counts_more_for_recent_films(tmp_path, monkeypatch, year, first):
    """Fans of the chosen film prefer one film; the other one resembles it."""
    monkeypatch.setattr("app.recommenders.hybrid.ALIKE_WEIGHT", 0)
    (tmp_path / "movies.csv").write_text(
        f"movieId,title,genres\n1,Chosen ({year}),Drama\n2,Fans ({year}),Drama\n3,Alike ({year}),Drama\n"
    )
    (tmp_path / "ratings.csv").write_text(
        "userId,movieId,rating,timestamp\n"
        + "".join(f"{user},{film},5,0\n" for user in range(30) for film in (1, 2))
        + "".join(f"{user},3,5,0\n" for user in range(20, 40))
    )
    np.savez(tmp_path / "profiles.npz", profiles=np.array([[1, 0], [0, 1], [1, 0]], np.float16))
    data = load_dataset(tmp_path)
    assert data.movies[Recommender(data).rank(0, [], "hybrid", 1).rows[0]].title == first
