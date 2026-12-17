"""Train KNN and EASE on MovieLens 32M and write what the server needs to dataset/model/.

    .venv\\Scripts\\python scripts\\train.py              the real model (all viewers)
    .venv\\Scripts\\python scripts\\train.py --holdout    a copy for evaluate.py that has
                                                        never seen the 6,000 test viewers

Takes several minutes and about 2.5 GB of temporary disk space.
"""

import argparse
import math
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import PROFILE_FILE  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.taste import count_pairs, fit_taste  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
RAW, SMALL = DATASET_DIR / "ml-32m", DATASET_DIR / "ml-latest-small"
MODEL, HOLDOUT = DATASET_DIR / "model", DATASET_DIR / "model-holdout"
MIN_FILM_RATINGS = 100  # rarer films have too little data to place well
TAGS_PER_FILM = 20
TEST_VIEWERS = 6000


def load_ratings() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    types = {"userId": "int32", "movieId": "int32", "rating": "float32", "timestamp": "int64"}
    parts = list(pd.read_csv(RAW / "ratings.csv", dtype=types, chunksize=4_000_000))
    return tuple(np.concatenate([p[c].to_numpy() for p in parts]) for c in types)


def pick_test_viewers(user, movie, film, rating, time) -> np.ndarray:
    """Viewers with enough ratings to test on. Skips anyone who is also in
    ml-latest-small, so models trained on that can be compared fairly."""
    total = np.bincount(user[film >= 0])
    liked = np.bincount(user[film >= 0], rating[film >= 0] >= 4, minlength=len(total))
    usable = (total >= 30) & (liked >= 10)
    if (SMALL / "ratings.csv").exists():
        small = pd.read_csv(SMALL / "ratings.csv")
        known = np.isin(time * 400_000 + movie, small["timestamp"] * 400_000 + small["movieId"])
        people, matches = np.unique(user[known], return_counts=True)
        usable[people[matches >= 10]] = False
    return np.random.default_rng(2026).choice(np.flatnonzero(usable), TEST_VIEWERS, replace=False)


def write_films(target: Path, film_ids: np.ndarray, skip_viewers: np.ndarray) -> None:
    keep = set(film_ids.tolist())
    for name in ("movies.csv", "links.csv"):
        table = pd.read_csv(RAW / name, dtype=str, keep_default_na=False)
        table[table["movieId"].astype(int).isin(keep)].to_csv(target / name, index=False)

    tags = pd.read_csv(RAW / "tags.csv", usecols=["userId", "movieId", "tag"]).dropna()
    tags = tags[tags["movieId"].isin(keep) & ~tags["userId"].isin(skip_viewers)]
    tags["tag"] = tags["tag"].str.lower().str.split().str.join(" ")
    counts = tags.groupby(["movieId", "tag"]).size().rename("uses").reset_index()
    counts = counts[(counts["uses"] >= 2) & (counts["tag"] != "")]
    counts = counts.sort_values(["movieId", "uses", "tag"], ascending=[True, False, True])
    counts = counts.groupby("movieId").head(TAGS_PER_FILM)
    # Repeat popular tags a little, so they count more without taking over.
    repeats = [1 + int(math.log2(uses)) for uses in counts["uses"]]
    counts.loc[counts.index.repeat(repeats), ["movieId", "tag"]].to_csv(
        target / "tags.csv", index=False
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--holdout", action="store_true", help="leave the test viewers out")
    holdout = parser.parse_args().holdout
    if not (RAW / "ratings.csv").exists():
        raise SystemExit("Run scripts/download_data.py first.")
    target = HOLDOUT if holdout else MODEL
    target.mkdir(parents=True, exist_ok=True)

    print("Reading ratings ...", flush=True)
    user, movie, rating, time = load_ratings()
    ids, counts = np.unique(movie, return_counts=True)
    film_ids = ids[counts >= MIN_FILM_RATINGS]
    lookup = np.full(ids.max() + 1, -1, np.int32)
    lookup[film_ids] = np.arange(len(film_ids))
    film = lookup[movie]

    held_out = np.empty(0, int)
    if holdout:
        held_out = pick_test_viewers(user, movie, film, rating, time)
    del movie, time
    used = film >= 0
    user, film, rating = user[used], film[used], rating[used]
    if holdout:
        test = np.isin(user, held_out)
        np.savez_compressed(
            target / "viewers.npz",
            viewers=held_out, user=user[test], film=film[test], rating=rating[test],
        )
        user, film, rating = user[~test], film[~test], rating[~test]
    n_films, n_viewers = len(film_ids), len(np.unique(user))
    print(f"{len(user):,} ratings, {n_viewers:,} viewers, {n_films:,} films", flush=True)

    write_films(target, film_ids, held_out)
    pd.DataFrame({
        "movieId": film_ids,
        "count": np.bincount(film, minlength=n_films),
        "sum": np.bincount(film, weights=rating, minlength=n_films),
    }).to_csv(target / "film_stats.csv", index=False)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workdir:
        pairs = count_pairs(user, film, rating, n_films, Path(workdir))
        del user, film, rating
        print("Training KNN and EASE ...", flush=True)
        model = fit_taste(pairs, n_viewers)
        del pairs
    model.save(target / MODEL_FILE)
    # Made from the previous films: add_recent_films.py and build_profiles.py redo them.
    (target / PROFILE_FILE).unlink(missing_ok=True)
    shutil.rmtree(target / "movielens", ignore_errors=True)
    print(f"Done: {target / MODEL_FILE} ({(target / MODEL_FILE).stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
