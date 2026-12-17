"""Describe every film by mood, theme and style, so "similar" means similar.

    .venv\\Scripts\\python scripts\\download_data.py ml-25m
    .venv\\Scripts\\python scripts\\build_profiles.py

Run it after train.py and add_recent_films.py. It writes profiles.npz to every
trained folder it finds. The source is MovieLens' tag genome, which scores
13,816 films on 1,128 tags. For films it leaves out, the profile is estimated
from their genres, tags and the films liked by the same viewers; the script
prints how close such estimates come for films where the truth is known.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import Ridge

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import PROFILE_FILE, Dataset, load_dataset  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.content import ContentModel  # noqa: E402
from app.recommenders.taste import TasteModel  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
GENOME = DATASET_DIR / "ml-25m" / "genome-scores.csv"
FOLDERS = ("model", "model-holdout", "model-recent-holdout")
SIZE = 128  # numbers per film; keeps 80% of the differences between films
CHECKED = 1500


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


def estimate(data: Dataset, taste: TasteModel, profiles: np.ndarray, known: np.ndarray) -> np.ndarray:
    """A profile for every film, learned from the `known` ones."""
    words = ContentModel(data)
    parts = [part for part in (words.genres, words.tags) if part is not None]
    for links in (taste.knn, taste.ease_many):
        parts.append(sparse.csr_matrix(unit(links.maximum(0)[:, known] @ profiles[known])))
    clues = sparse.hstack(parts).tocsr()
    return unit(Ridge(alpha=1.0).fit(clues[known], profiles[known]).predict(clues))


def main() -> None:
    if not GENOME.exists():
        raise SystemExit("Run scripts/download_data.py ml-25m first.")
    genome = pd.read_csv(GENOME, dtype={"movieId": "int32", "tagId": "int16", "relevance": "float32"})
    ids, film = np.unique(genome["movieId"], return_inverse=True)
    scores = np.zeros((len(ids), genome["tagId"].max()), np.float32)
    scores[film, genome["tagId"] - 1] = genome["relevance"]
    del genome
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
        guess = estimate(data, taste, profiles, np.setdiff1d(known, hidden))[hidden]
        match = (guess * profiles[hidden]).sum(axis=1).mean()
        missing = np.flatnonzero(source < 0)
        profiles[missing] = estimate(data, taste, profiles, known)[missing]
        np.savez_compressed(folder / PROFILE_FILE, profiles=profiles.astype(np.float16))
        print(f"{folder.name}: {len(known):,} films from the genome, {len(missing):,} estimated "
              f"(estimates match the truth {match:.2f} out of 1)", flush=True)


if __name__ == "__main__":
    main()
