"""Estimating what a film is like when the tag genome doesn't cover it."""

import json

import numpy as np

from app.data import load_dataset
from scripts.build_profiles import article_clues, ridge


def test_an_article_tells_what_an_untagged_film_is_like(tmp_path):
    plots = ["astronauts drift through space"] * 6 + ["detectives chase a killer"] * 6
    plots += ["cooks run a kitchen"] * 8
    films = range(1, len(plots) + 1)
    (tmp_path / "movies.csv").write_text(
        "movieId,title,genres\n" + "".join(f"{film},Film {film} (2020),Drama\n" for film in films)
    )
    (tmp_path / "ratings.csv").write_text("userId,movieId,rating,timestamp\n1,1,5,0\n")
    (tmp_path / "wikipedia.jsonl").write_text(
        "\n".join(json.dumps({"movieId": str(film), "genres": ["drama film"], "text": plot}) for film, plot in zip(films, plots))
    )
    clues = article_clues(load_dataset(tmp_path), tmp_path / "wikipedia.jsonl")
    known = np.array([0, 1, 2, 3, 6, 7, 8, 9])
    guess = ridge(clues[:1], known, np.repeat([[1.0, 0.0], [0.0, 1.0]], 4, axis=0))
    assert guess[5].argmax() == 0 and guess[11].argmax() == 1


def test_articles_are_optional(tmp_path):
    assert article_clues(None, tmp_path / "missing.jsonl") == []
