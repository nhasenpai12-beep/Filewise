"""Naming the moods and themes two films share."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.data import PROFILE_FILE
from app.main import create_app
from app.themes import NAMES, THEMES, SharedThemes, theme_scores
from tests.test_api import AUTH, MOVIES, RATINGS, TAGS, TOKEN


def scores(*films: dict[str, float]) -> np.ndarray:
    table = np.zeros((len(films), len(NAMES)), np.float16)
    for row, film in enumerate(films):
        for name, score in film.items():
            table[row, NAMES.index(name)] = score
    return table


def test_near_copies_of_a_tag_count_as_one_theme():
    tags = [tag for group in THEMES.values() for tag in group]
    table = np.zeros((1, len(tags)))
    table[0, tags.index("wwii")] = 0.9
    assert theme_scores(table, tags)[0, NAMES.index("world war ii")] == 0.9


def test_only_clear_shared_themes_count_and_rare_ones_come_first():
    films = [{"tense": 0.9, "chess": 0.8, "dogs": 0.9}, {"tense": 0.9, "chess": 0.8, "dogs": 0.3}]
    shared = SharedThemes(scores(*films, *[{"tense": 0.9}] * 5, *[{}] * 5))
    assert shared.between(0, 1)[0] == ["chess", "tense"]
    assert shared.between(0, 11) == ([], 0)
    assert shared.between(0, 2) == ([], 0)  # just "tense" isn't worth saying


@pytest.fixture
def client(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "tags.csv").write_text(TAGS)
    films = len(MOVIES.strip().splitlines()) - 1
    table = scores(
        {"time travel": 0.9, "chess": 0.8}, {"time travel": 0.8, "chess": 0.7}, *[{}] * (films - 2))
    np.savez(
        tmp_path / PROFILE_FILE, profiles=np.ones((films, 2)), themes=table, theme_names=np.array(NAMES)
    )
    app = create_app(tmp_path, token=TOKEN, min_ratings=1, embedder=None)
    with TestClient(app, headers=AUTH) as client:
        yield client


def reasons(client, seeds, method="hybrid"):
    body = {"seedMovieIds": seeds, "method": method, "limit": 5}
    items = client.post("/recommendations", json=body).json()["items"]
    return {item["movie"]["id"]: item["reasons"] for item in items}


def test_reasons_name_what_films_have_in_common(client):
    assert reasons(client, ["1"])["2"][0] == "In common: time travel, chess"
    assert "In common: time travel, chess" in reasons(client, ["1"], "content_based")["2"]
    assert reasons(client, ["1", "4"])["2"][0] == "In common with Space One: time travel, chess"
