"""Describe every film by mood, theme and style, so "similar" means similar.

    .venv\\Scripts\\python scripts\\download_data.py ml-25m
    .venv\\Scripts\\python scripts\\build_profiles.py

Run it after train.py and add_recent_films.py. It writes profiles.npz to every
trained folder it finds. The source is MovieLens' tag genome, which scores
13,816 films on 1,128 tags. For films it leaves out, the profile is estimated
from their genres, tags, the films liked by the same viewers, and their
Wikipedia article if scripts/fetch_wikipedia.py has run. The script prints how
close such estimates come for films where the truth is known, pretending they
have no tags, as newer films don't.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.linalg import cho_factor, cho_solve
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import PROFILE_FILE, WIKI_FILE, Dataset, load_dataset  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.content import ContentModel  # noqa: E402
from app.recommenders.taste import TasteModel  # noqa: E402
from app.themes import CLEAR, NAMES, theme_scores  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
GENOME = DATASET_DIR / "ml-25m" / "genome-scores.csv"
TAGS = DATASET_DIR / "ml-25m" / "genome-tags.csv"
FOLDERS = ("model", "model-holdout", "model-recent-holdout")
SIZE = 128  # numbers per film; keeps 80% of the differences between films
CHECKED = 1500
SMOOTHING = 3.0  # higher trusts each clue less
CAUTION = 0.05  # estimated themes come out low, so this much less is enough to count


def unit(rows: np.ndarray) -> np.ndarray:
    return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-9)


def genome_profiles(scores: np.ndarray, reach: np.ndarray, average: np.ndarray) -> np.ndarray:
    """Tag scores, minus what fame and quality alone explain, squeezed into SIZE numbers."""
    fame = np.log1p(reach)
    plain = np.stack([np.ones(len(fame)), fame, fame**2, average, average**2], 1)
    rest = scores - plain @ np.linalg.lstsq(plain, scores, rcond=None)[0]
    rest = (rest / (np.sqrt(rest.std(axis=0)) + 1e-6)).astype(np.float32)
    left, size, _ = np.linalg.svd(rest - rest.mean(axis=0), full_matrices=False)
    return unit(left[:, :SIZE] * size[:SIZE])


def article_clues(data: Dataset, path: Path) -> list[sparse.csr_matrix]:
    """The words of every film's article, and the facts known about it."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as lines:
        articles = {article["movieId"]: article for article in map(json.loads, lines)}
    films = [articles.get(movie.id, {}) for movie in data.movies]
    words = TfidfVectorizer(
        sublinear_tf=True, stop_words="english", token_pattern=r"[^\W\d_][\w-]{2,}", min_df=5, max_df=0.4
    )
    facts = TfidfVectorizer(sublinear_tf=True, analyzer=lambda found: found, min_df=3)
    kinds = ("genres", "subjects", "places", "directors")
    return [
        words.fit_transform([film.get("text", "") for film in films]).astype(np.float32),
        facts.fit_transform([[(k, v) for k in kinds for v in film.get(k, [])] for film in films]).astype(np.float32),
    ]


def ridge(parts: list, known: np.ndarray, truth: np.ndarray) -> np.ndarray:
    """Ridge regression on all `parts` side by side, for every row.

    Solved by comparing films with films: there are far fewer films than words.
    """
    mean = truth.mean(axis=0)
    alike = np.zeros((len(known), len(known)), np.float32)
    for part in parts:
        rows = part[known]
        for start in range(0, len(known), 500):
            block = rows[start : start + 500] @ rows.T
            alike[start : start + 500] += block.toarray() if sparse.issparse(block) else block
    alike[np.diag_indices(len(known))] += SMOOTHING
    weights = cho_solve(cho_factor(alike, overwrite_a=True), truth - mean)
    return mean + sum(part @ (part[known].T @ weights) for part in parts)


def estimate(
    data: Dataset,
    taste: TasteModel,
    profiles: np.ndarray,
    themes: np.ndarray,
    known: np.ndarray,
    articles: list[sparse.csr_matrix],
) -> tuple[np.ndarray, np.ndarray]:
    """A profile and theme scores for every film, learned from the `known` ones."""
    words = ContentModel(data)
    parts = [part for part in (words.genres, words.tags, *articles) if part is not None]
    for links in (taste.knn, taste.ease_many):
        parts.append(unit(links.maximum(0)[:, known] @ profiles[known]))
    truth = np.hstack([profiles[known], themes[known]])
    guess = ridge(parts, known, truth)
    return unit(guess[:, :SIZE]), np.clip(guess[:, SIZE:] + CAUTION, 0, 1)


def main() -> None:
    if not GENOME.exists():
        raise SystemExit("Run scripts/download_data.py ml-25m first.")
    genome = pd.read_csv(GENOME, dtype={"movieId": "int32", "tagId": "int16", "relevance": "float32"})
    ids, film = np.unique(genome["movieId"], return_inverse=True)
    scores = np.zeros((len(ids), genome["tagId"].max()), np.float32)
    scores[film, genome["tagId"] - 1] = genome["relevance"]
    del genome
    tags = pd.read_csv(TAGS).sort_values("tagId")["tag"].tolist()
    named = theme_scores(scores, tags)
    place = {str(movie_id): row for row, movie_id in enumerate(ids)}

    for folder in (DATASET_DIR / name for name in FOLDERS):
        if not (folder / MODEL_FILE).exists():
            continue
        data, taste = load_dataset(folder), TasteModel.load(folder / MODEL_FILE)
        source = np.array([place.get(movie.id, -1) for movie in data.movies])
        known = np.flatnonzero(source >= 0)
        profiles = np.zeros((len(source), SIZE), np.float32)
        profiles[known] = genome_profiles(
            scores[source[known]], data.reach[known], data.average[known]
        )
        hidden = np.random.default_rng(1).choice(known, CHECKED, replace=False)
        themes = np.zeros((len(source), len(NAMES)), np.float32)
        themes[known] = named[source[known]]
        articles = article_clues(data, DATASET_DIR / "model" / WIKI_FILE)
        untagged = set(hidden.tolist())
        tags = data.tags
        data.tags = [[] if row in untagged else own for row, own in enumerate(tags)]
        others = np.setdiff1d(known, hidden)
        guess, guessed = estimate(data, taste, profiles, themes, others, articles)
        data.tags = tags
        match = (guess * profiles)[hidden].sum(axis=1).mean()
        right = (themes[hidden] >= 0.5)[guessed[hidden] >= CLEAR].mean()
        missing = np.flatnonzero(source < 0)
        guess, guessed = estimate(data, taste, profiles, themes, known, articles)
        profiles[missing], themes[missing] = guess[missing], guessed[missing]
        np.savez_compressed(
            folder / PROFILE_FILE,
            profiles=profiles.astype(np.float16),
            themes=themes.astype(np.float16),
            theme_names=np.array(NAMES),
        )
        print(f"{folder.name}: {len(known):,} films from the genome, {len(missing):,} estimated "
              f"(estimates match the truth {match:.2f} out of 1, "
              f"and {right:.0%} of their themes are right)", flush=True)


if __name__ == "__main__":
    main()
