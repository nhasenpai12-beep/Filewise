"""Add films MovieLens 32M is missing (mostly 2023-2025) using Letterboxd ratings.

    .venv\\Scripts\\python scripts\\download_data.py letterboxd
    .venv\\Scripts\\python scripts\\add_recent_films.py            extend dataset/model/
    .venv\\Scripts\\python scripts\\add_recent_films.py --holdout  a copy for evaluate_recent.py
                                                             that never saw 600 test viewers

Run it after train.py. Films MovieLens already covers keep their links exactly
as trained there. Links to and from the added films are learned from Letterboxd
viewers only: pooling everyone would make new films look unpopular, because
200,000 MovieLens viewers stopped rating before they came out.

Titles, years and genres come from IMDb's non-commercial datasets. Letterboxd
has no IMDb ids, so films are matched by title and year; unclear ones are skipped.
"""

import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import PROFILE_FILE, fold  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.taste import TasteModel, count_pairs, fit_taste  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
RATINGS = DATASET_DIR / "letterboxd" / "ratings.csv"
IMDB = DATASET_DIR / "imdb"
MODEL, HOLDOUT = DATASET_DIR / "model", DATASET_DIR / "model-recent-holdout"
BASE_FILES = ("movies.csv", "links.csv", "tags.csv", "film_stats.csv", MODEL_FILE)
MIN_FILM_RATINGS = 100
TEST_VIEWERS = 600
IMDB_GENRES = {"Family": "Children", "Music": "Musical", "Biography": "Drama"}
MOVIELENS_GENRES = {
    "Action", "Adventure", "Animation", "Children", "Comedy", "Crime", "Documentary", "Drama",
    "Fantasy", "Film-Noir", "Horror", "Musical", "Mystery", "Romance", "Sci-Fi", "Thriller",
    "War", "Western",
}
NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}


def slug(title: str) -> str:
    """The way Letterboxd writes titles in its addresses: 'Don't Look Up' -> dont-look-up."""
    plain = re.sub(r"['’‘`´.]", "", fold(title))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def loose(text: str) -> str:
    """A forgiving spelling, for 'WALL·E' vs walle and 'Episode VIII - The Last Jedi'."""
    text = re.sub(r"-episode-[ivx]+-", "-", text)
    words = [NUMBERS.get(word, word) for word in text.split("-") if word not in ("x", "and")]
    return "".join(words).removesuffix("part1")


def load_imdb() -> pd.DataFrame:
    votes = pd.read_csv(IMDB / "title.ratings.tsv.gz", sep="\t")
    votes = votes[votes["numVotes"] >= 200].set_index("tconst")
    columns = ["tconst", "titleType", "primaryTitle", "originalTitle", "isAdult", "startYear", "genres"]
    parts = []
    for part in pd.read_csv(
        IMDB / "title.basics.tsv.gz", sep="\t", dtype=str, quoting=3, na_values="\\N",
        usecols=columns, chunksize=1_000_000,
    ):
        part = part[part["tconst"].isin(votes.index) & (part["isAdult"] == "0")]
        parts.append(part[part["titleType"].isin(["movie", "tvMovie", "video", "short"])])
    films = pd.concat(parts).dropna(subset=["startYear", "primaryTitle"])
    films["year"] = films["startYear"].astype(int)
    return films.join(votes, on="tconst").reset_index(drop=True)


def match_films(letterboxd: pd.DataFrame, imdb: pd.DataFrame) -> pd.DataFrame:
    """One IMDb film per Letterboxd film, leaving out anything unclear."""
    exact, similar = {}, {}
    for row, primary, original in imdb[["primaryTitle", "originalTitle"]].itertuples():
        for name in {slug(primary), slug(str(original))}:
            exact.setdefault(name, []).append(row)
            similar.setdefault(loose(name), []).append(row)
    years, votes = imdb["year"].to_numpy(), imdb["numVotes"].to_numpy()
    taken = set(letterboxd["slug"])

    def find(name: str) -> int | None:
        dated = re.match(r"^(.+)-((?:18|19|20)\d\d)(?:-\d)?$", name)
        if dated:  # later films with a used title get a year: nosferatu-2024
            rows = exact.get(dated[1], []) or similar.get(loose(dated[1]), [])
            same_year = [row for row in rows if years[row] == int(dated[2])]
            rows = same_year or [row for row in rows if abs(years[row] - int(dated[2])) == 1]
            if rows:
                return clear_winner(rows)
        rows = exact.get(name) or similar.get(loose(name), [])
        return clear_winner([row for row in rows if f"{name}-{years[row]}" not in taken])

    def clear_winner(rows: list[int]) -> int | None:
        ranked = sorted(set(rows), key=lambda row: -votes[row])
        if not ranked or (len(ranked) > 1 and votes[ranked[1]] > 0.2 * votes[ranked[0]]):
            return None
        return ranked[0]

    found = letterboxd.assign(row=[find(name) for name in letterboxd["slug"]]).dropna(subset=["row"])
    found["row"] = found["row"].astype(int)
    found = found.sort_values("count", ascending=False).drop_duplicates("row")
    found = found.join(imdb, on="row")
    # A wrong match usually shows: the two sites' scores for it disagree wildly.
    slope, start = np.polyfit(found["averageRating"], found["mean"], 1)
    gap = found["mean"] - (start + slope * found["averageRating"])
    return found[gap.abs() < 3.5 * gap.std()]


def extend(base: TasteModel, recent: TasteModel, n_old: int, place: np.ndarray) -> TasteModel:
    """Put `recent`'s links that touch an added film next to `base`'s links.

    `place` says where each of recent's films sits in the combined list. Each
    film's recent links are rescaled so that, on films both models know, the two
    agree on average.
    """
    n = int(max(n_old, place.max() + 1))
    result = {}
    for name in TasteModel.__dataclass_fields__:
        old = getattr(base, name).tocoo()
        links = getattr(recent, name).tocoo()
        row, column, value = place[links.row], place[links.col], links.data
        if name in ("knn", "ease_few", "ease_many"):
            known = (row < n_old) & (column < n_old) & (value > 0)
            here = sparse.csr_matrix((value[known], (row[known], column[known])), (n_old, n_old))
            there = getattr(base, name)
            positive = there.maximum(0)
            both = here.multiply(positive > 0), positive.multiply(here > 0)
            mine, theirs = (np.asarray(part.sum(axis=1)).ravel() for part in both)
            overlap = np.asarray((both[0] > 0).sum(axis=1)).ravel()
            usable = (overlap >= 10) & (mine > 0)
            ratio = np.where(usable, theirs / np.maximum(mine, 1e-9), np.nan)
            typical = np.nanmedian(ratio)
            scale = np.full(n, typical)
            scale[:n_old] = np.clip(np.nan_to_num(ratio, nan=typical), typical / 2, typical * 2)
            value = (value * scale[row]).astype(np.float32)
        added = (row >= n_old) | (column >= n_old)
        result[name] = sparse.csr_matrix(
            (
                np.concatenate([old.data, value[added]]).astype(old.data.dtype),
                (np.concatenate([old.row, row[added]]), np.concatenate([old.col, column[added]])),
            ),
            (n, n),
        )
    return TasteModel(**result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--holdout", action="store_true", help="leave the test viewers out")
    holdout = parser.parse_args().holdout
    if not RATINGS.exists():
        raise SystemExit("Run scripts/download_data.py letterboxd first.")
    if not (MODEL / MODEL_FILE).exists():
        raise SystemExit("Run scripts/train.py first.")
    base_dir = MODEL / "movielens"  # train.py's untouched output, so this can run again
    if not base_dir.exists():
        base_dir.mkdir()
        for name in BASE_FILES:
            shutil.copy2(MODEL / name, base_dir / name)
    target = HOLDOUT if holdout else MODEL
    target.mkdir(exist_ok=True)

    print("Reading Letterboxd ratings ...", flush=True)
    ratings = pd.concat(
        pd.read_csv(RATINGS, chunksize=2_000_000, usecols=["user", "movie_id", "rating"],
                    dtype={"user": "int32", "movie_id": "int32", "rating": "float32"})
    )
    names = pd.concat(
        part.drop_duplicates()
        for part in pd.read_csv(RATINGS, chunksize=2_000_000, usecols=["movie_id", "title"], dtype={"title": str})
    ).drop_duplicates("movie_id").set_index("movie_id")["title"]
    totals = ratings.groupby("movie_id")["rating"].agg(["count", "mean"])
    totals = totals[totals["count"] >= MIN_FILM_RATINGS]
    totals["slug"] = names.reindex(totals.index).astype(str)

    print("Matching films with IMDb ...", flush=True)
    matched = match_films(totals.reset_index(), load_imdb())
    links = pd.read_csv(base_dir / "links.csv", dtype=str, keep_default_na=False)
    stats = pd.read_csv(base_dir / "film_stats.csv", dtype={"movieId": str})
    movies = pd.read_csv(base_dir / "movies.csv", dtype=str, keep_default_na=False)
    row_of = {movie_id: row for row, movie_id in enumerate(movies["movieId"])}
    by_imdb = {f"tt{imdb.zfill(7)}": row_of[m] for m, imdb in zip(links["movieId"], links["imdbId"])}
    matched["place"] = matched["tconst"].map(by_imdb)
    is_new = matched["place"].isna()
    matched = matched[~is_new | matched["titleType"].isin(["movie", "tvMovie"])].copy()
    is_new = matched["place"].isna()
    n_old = len(movies)
    matched.loc[is_new, "place"] = np.arange(n_old, n_old + is_new.sum())
    added = matched[is_new]
    print(f"{len(matched):,} films matched: {(~is_new).sum():,} known, {len(added):,} added", flush=True)

    held_out = np.empty(0, int)
    if holdout:
        people = np.unique(ratings["user"])
        held_out = np.random.default_rng(2026).choice(people, TEST_VIEWERS, replace=False)
    column_of = pd.Series(np.arange(len(matched)), index=matched["movie_id"])
    ratings = ratings[ratings["movie_id"].isin(column_of.index)]
    column = column_of.loc[ratings["movie_id"]].to_numpy()
    user, stars = ratings["user"].to_numpy(), ratings["rating"].to_numpy()
    del ratings
    place = matched["place"].to_numpy(int)
    test = np.isin(user, held_out)
    if holdout:
        np.savez_compressed(
            target / "viewers.npz",
            viewers=held_out, user=user[test], film=place[column[test]], rating=stars[test],
        )
    user, column, stars = user[~test], column[~test], stars[~test]

    # How many MovieLens viewers an added film would likely have, judging by known
    # films from recent years with as many Letterboxd ratings.
    known = matched[~is_new]
    recent_known = known[known["year"].between(2012, 2021)]
    old_counts = stats.set_index("movieId")["count"].reindex(movies["movieId"]).to_numpy()
    power, level = np.polyfit(
        np.log(recent_known["count"]), np.log(old_counts[recent_known["place"].astype(int)]), 1
    )
    stats["reach"] = stats["count"]
    counts = np.bincount(column, minlength=len(matched))[is_new.to_numpy()]
    sums = np.bincount(column, stars, minlength=len(matched))[is_new.to_numpy()]
    reach = np.rint(np.exp(level) * np.maximum(counts, 1) ** power).astype(int)
    print(f"The best-known added film counts as {reach.max():,} MovieLens ratings", flush=True)

    ids = added["tconst"].to_numpy()
    genres = [
        "|".join(dict.fromkeys(
            g for g in (IMDB_GENRES.get(x, x) for x in str(text).split(",")) if g in MOVIELENS_GENRES
        )) or "(no genres listed)"
        for text in added["genres"]
    ]
    titles = [f"{title} ({year})" for title, year in zip(added["primaryTitle"], added["year"])]

    def append(table: pd.DataFrame, name: str, **columns) -> None:
        pd.concat([table, pd.DataFrame(columns)]).to_csv(target / name, index=False)

    append(movies, "movies.csv", movieId=ids, title=titles, genres=genres)
    append(stats, "film_stats.csv", movieId=ids, count=counts, sum=sums, reach=reach)
    old_tmdb = pd.read_csv(target / "links.csv", dtype=str, keep_default_na=False) if (
        target / "links.csv").exists() else links
    tmdb = dict(zip(old_tmdb["movieId"], old_tmdb["tmdbId"]))  # ids found by an earlier run
    append(links, "links.csv", movieId=ids, imdbId=[i[2:] for i in ids],
           tmdbId=[tmdb.get(i, "") for i in ids])
    shutil.copy2(base_dir / "tags.csv", target / "tags.csv")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as workdir:
        pairs = count_pairs(user, column, stars, len(matched), Path(workdir), batch=1500)
        n_viewers = len(np.unique(user))
        del user, column, stars
        print("Training on Letterboxd viewers ...", flush=True)
        recent = fit_taste(pairs, n_viewers)
        del pairs
    base = TasteModel.load(base_dir / MODEL_FILE)
    extend(base, recent, n_old, place).save(target / MODEL_FILE)
    (target / PROFILE_FILE).unlink(missing_ok=True)  # made for the previous films
    print(f"Done: {target}. Now run add_titles.py, build_profiles.py,"
          " fetch_images.py and fetch_details.py.")


if __name__ == "__main__":
    main()
