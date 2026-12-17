"""Give films the titles people know them by, using IMDb's.

    .venv\\Scripts\\python scripts\\download_data.py letterboxd
    .venv\\Scripts\\python scripts\\add_titles.py

MovieLens keeps the title a film had when it was added: "Avengers: Infinity War -
Part II" for Avengers: Endgame. This writes titles.csv to the trained model
folder. The app shows IMDb's title and finds a film by either one.
"""

import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import TITLES_FILE, clean_title, fold  # noqa: E402
from app.search import plain  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
MODEL = DATASET_DIR / "model"
BASICS = DATASET_DIR / "imdb" / "title.basics.tsv.gz"


def key(title: str) -> str:
    return plain(fold(title))


def main() -> None:
    if not BASICS.exists():
        raise SystemExit("Run scripts/download_data.py letterboxd first.")
    links = pd.read_csv(MODEL / "links.csv", dtype=str, keep_default_na=False)
    links["tconst"] = "tt" + links["imdbId"].str.zfill(7)
    movies = pd.read_csv(MODEL / "movies.csv", dtype=str, keep_default_na=False)
    films = movies.merge(links, on="movieId")
    columns = ["tconst", "primaryTitle", "originalTitle", "startYear"]
    imdb = pd.concat(
        part[part["tconst"].isin(films["tconst"])]
        for part in pd.read_csv(BASICS, sep="\t", dtype=str, quoting=3, na_values="\\N",
                                usecols=columns, chunksize=1_000_000)
    )
    films = films.merge(imdb, on="tconst").dropna(subset=["primaryTitle"])
    ours = [clean_title(title) for title in films["title"]]
    taken = Counter(key(title) for title, _ in ours)

    rows = []
    for movie_id, (title, year), primary, original, start in zip(
        films["movieId"], ours, films["primaryTitle"], films["originalTitle"], films["startYear"]
    ):
        wrong_film = year and str(start).isdigit() and abs(year - int(start)) > 2
        if wrong_film or primary.startswith("Episode #"):
            continue
        # Ringu stays "Ringu (Ring)": IMDb's "The Ring" would pass for the remake.
        renamed = not set(key(primary).split()) <= set(key(title).split())
        shown = title if renamed and taken[key(primary)] else primary
        rows.append((movie_id, shown, original))
    pd.DataFrame(rows, columns=["movieId", "title", "originalTitle"]).to_csv(
        MODEL / TITLES_FILE, index=False
    )
    print(f"Done: titles for {len(rows):,} of {len(movies):,} films")


if __name__ == "__main__":
    main()
