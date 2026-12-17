"""Load the MovieLens CSV files into the shapes the recommenders need."""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .schemas import Movie
from .themes import NAMES

TITLE_WITH_YEAR = re.compile(r"^(.*?)\s*\((\d{4})\)\s*$")
TRAILING_ARTICLE = re.compile(r"^(.*?), (The|A|An)( \(.*\))?$")
PRIOR_STRENGTH = 10  # how many "average" ratings every movie starts with
NOT_GENRES = {"(no genres listed)", "IMAX"}  # IMAX is a screen format, not a genre
POSTER_BASE = "https://image.tmdb.org/t/p/w342"
TITLES_FILE = "titles.csv"  # written by scripts/add_titles.py
PROFILE_FILE = "profiles.npz"  # written by scripts/build_profiles.py
SERIES_FILE = "series.csv"  # written by scripts/build_series.py
WIKI_FILE = "wikipedia.jsonl"  # written by scripts/fetch_wikipedia.py
BACKDROP_BASE = "https://image.tmdb.org/t/p/w1280"
IMAGE_PATH = re.compile(r"^/[A-Za-z0-9_-]+\.(jpg|jpeg|png|webp)$")


def clean_title(raw: str) -> tuple[str, int | None]:
    """'Matrix, The (1999)' -> ('The Matrix', 1999)."""
    raw = raw.strip()
    match = TITLE_WITH_YEAR.match(raw)
    title, year = (match.group(1), int(match.group(2))) if match else (raw, None)
    article = TRAILING_ARTICLE.match(title)
    if article:
        name, word, alternate = article.groups()
        title = f"{word} {name}{alternate or ''}"
    return title, year


def fold(text: str) -> str:
    """Lowercase, strip accents and squash spaces so 'Amélie' matches 'amelie'."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.lower().split())


def image_url(base: str, path: object) -> str | None:
    """Turn a TMDB path like '/abc.jpg' into a full URL, rejecting anything odd."""
    return f"{base}{path}" if isinstance(path, str) and IMAGE_PATH.match(path) else None


def load_images(directory: Path) -> dict[str, tuple[str | None, str | None]]:
    path = directory / "tmdb_images.csv"
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {
        movie_id: (image_url(POSTER_BASE, poster), image_url(BACKDROP_BASE, backdrop))
        for movie_id, poster, backdrop in table[
            ["movieId", "posterPath", "backdropPath"]
        ].itertuples(index=False)
    }


def load_titles(directory: Path) -> dict[str, tuple[str, str]]:
    """Better titles than MovieLens's, where we have them: (to show, original)."""
    path = directory / TITLES_FILE
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {m: (title, original) for m, title, original in table.itertuples(index=False)}


def load_tmdb_ids(directory: Path) -> dict[str, str]:
    path = directory / "links.csv"
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {
        movie_id: tmdb_id
        for movie_id, tmdb_id in zip(table["movieId"], table["tmdbId"].str.removesuffix(".0"))
        if tmdb_id.isdigit()
    }


def load_series(directory: Path) -> dict[str, str]:
    """Movie id -> series id, for films that belong to a series."""
    path = directory / SERIES_FILE
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str)
    return dict(zip(table["movieId"], table["seriesId"]))


def load_profiles(directory: Path, n_movies: int) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Every film's profile, and how well each named theme fits it."""
    path = directory / PROFILE_FILE
    if not path.exists():
        return None, None
    with np.load(path) as file:
        profiles = file["profiles"].astype(np.float32)
        named = "themes" in file and file["theme_names"].tolist() == NAMES
        themes = file["themes"].astype(np.float32) if named else None
    if len(profiles) != n_movies:
        raise ValueError(f"{PROFILE_FILE} and movies.csv don't match. Run scripts/build_profiles.py.")
    return profiles, themes


@dataclass
class Dataset:
    movies: list[Movie]  # row i describes movie i
    index_of: dict[str, int]  # MovieLens id -> row number
    search_text: list[str]  # folded "title year" per movie
    other_titles: list[list[str]]  # more names to find each movie by
    tags: list[list[str]]  # user-written tags per movie
    user_idx: np.ndarray  # one entry per rating: which user...
    item_idx: np.ndarray  # ...rated which movie...
    rating: np.ndarray  # ...how many stars (0.5 to 5)
    n_users: int
    rating_count: np.ndarray  # how many people rated each movie
    average: np.ndarray  # plain average stars per movie (for display)
    quality: np.ndarray  # 0..1, a cautious average rating per movie
    reach: np.ndarray | None = None  # rating_count, but comparable between rating sources
    series: dict[str, str] = field(default_factory=dict)  # movie id -> series id
    tmdb_ids: dict[str, str] = field(default_factory=dict)  # movie id -> TMDB id
    profiles: np.ndarray | None = None  # mood, theme and style, one unit-length row per movie
    themes: np.ndarray | None = None  # 0..1, how well each of themes.NAMES fits each movie

    def __post_init__(self) -> None:
        if self.reach is None:
            self.reach = self.rating_count

    def rows(self, movie_ids: list[str]) -> list[int]:
        """Row numbers of the movies we have."""
        return [self.index_of[m] for m in movie_ids if m in self.index_of]


def load_dataset(directory: Path) -> Dataset:
    movies_df = pd.read_csv(directory / "movies.csv", dtype={"movieId": str})
    tags_path = directory / "tags.csv"
    tags_df = (
        pd.read_csv(tags_path, dtype={"movieId": str, "tag": str})
        if tags_path.exists()
        else pd.DataFrame({"movieId": [], "tag": []})
    )

    images = load_images(directory)
    titles = load_titles(directory)
    other_titles: list[list[str]] = []
    movies: list[Movie] = []
    for movie_id, raw_title, raw_genres in movies_df[
        ["movieId", "title", "genres"]
    ].itertuples(index=False):
        title, year = clean_title(raw_title)
        shown, original = titles.get(movie_id, (title, title))
        other_titles.append(sorted({title, original} - {shown}))
        genres = [g for g in raw_genres.split("|") if g not in NOT_GENRES]
        poster, backdrop = images.get(movie_id, (None, None))
        movies.append(
            Movie(
                id=movie_id,
                title=shown,
                year=year,
                genres=genres,
                poster_url=poster,
                backdrop_url=backdrop,
            )
        )
    index_of = {movie.id: row for row, movie in enumerate(movies)}
    search_text = [fold(f"{movie.title} {movie.year or ''}") for movie in movies]

    tags: list[list[str]] = [[] for _ in movies]
    for movie_id, tag in tags_df[["movieId", "tag"]].dropna().itertuples(index=False):
        normalized = " ".join(str(tag).lower().split())
        if movie_id in index_of and normalized:
            tags[index_of[movie_id]].append(normalized)

    stats_path = directory / "film_stats.csv"
    if stats_path.exists():  # a trained folder: only totals per movie, no single ratings
        stats = pd.read_csv(stats_path, dtype={"movieId": str}).set_index("movieId")
        stats = stats.reindex([movie.id for movie in movies]).fillna(0)
        user_idx, item_idx, rating = np.empty(0, int), np.empty(0, int), np.empty(0)
        n_users = 0
        totals = rating_totals(stats["count"].to_numpy(int), stats["sum"].to_numpy(float))
        if "reach" in stats:
            totals["reach"] = stats["reach"].to_numpy(int)
    else:
        ratings_df = pd.read_csv(directory / "ratings.csv", dtype={"movieId": str})
        ratings_df = ratings_df[ratings_df["movieId"].isin(list(index_of))]
        item_idx = ratings_df["movieId"].map(index_of).to_numpy(dtype=np.int64)
        user_idx, users = pd.factorize(ratings_df["userId"])
        user_idx = user_idx.astype(np.int64)
        rating = ratings_df["rating"].to_numpy(dtype=float)
        n_users = len(users)
        totals = rating_stats(item_idx, rating, len(movies))

    profiles, themes = load_profiles(directory, len(movies))
    return Dataset(
        movies=movies,
        index_of=index_of,
        search_text=search_text,
        other_titles=other_titles,
        tags=tags,
        user_idx=user_idx,
        item_idx=item_idx,
        rating=rating,
        n_users=n_users,
        series=load_series(directory),
        tmdb_ids=load_tmdb_ids(directory),
        profiles=profiles,
        themes=themes,
        **totals,
    )


def rating_stats(item_idx: np.ndarray, rating: np.ndarray, n_movies: int) -> dict:
    return rating_totals(
        np.bincount(item_idx, minlength=n_movies),
        np.bincount(item_idx, weights=rating, minlength=n_movies),
    )


def rating_totals(rating_count: np.ndarray, rating_sum: np.ndarray) -> dict:
    global_mean = rating_sum.sum() / rating_count.sum() if rating_count.sum() else 3.0
    cautious_mean = (rating_sum + PRIOR_STRENGTH * global_mean) / (
        rating_count + PRIOR_STRENGTH
    )
    return {
        "rating_count": rating_count,
        "average": rating_sum / np.maximum(rating_count, 1),
        "quality": (cautious_mean - 0.5) / 4.5,
    }
