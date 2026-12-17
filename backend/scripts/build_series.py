"""Work out which films belong to the same series, so lists don't fill up with sequels.

    .venv\\Scripts\\python scripts\\build_series.py

Run it after fetch_wikipedia.py; it takes seconds. Films are joined when
Wikidata says one follows the other, when they share a series name, or when a
film is called exactly that ("Iron Man").
"""

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import SERIES_FILE, WIKI_FILE, load_dataset  # noqa: E402

DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"
FOLDERS = ("model", "model-holdout", "model-recent-holdout")
# Studio catalogues, best-of lists and shared universes: more than one story.
NOT_A_SERIES = re.compile(
    r"^list of|^https?:|\bfeature|greatest|in film$|universe|verse$|saga$|phase|original movies|"
    r"productions|anthology|trilogy of|\bdisney'?s?\b|pixar|ghibli|dreamworks",
    re.IGNORECASE,
)


def find_series(films: list[dict]) -> dict[str, str]:
    """Movie id -> an id shared by everything in its series. Films on their own are left out."""
    parent: dict[str, str] = {film["imdbId"]: film["imdbId"] for film in films}

    def root(name: str) -> str:
        while parent[name] != name:
            parent[name] = name = parent[parent[name]]
        return name

    def join(one: str, other: str) -> None:
        parent[root(one)] = root(other)

    for film in films:
        for other in film.get("before", []) + film.get("after", []):
            if other in parent:
                join(film["imdbId"], other)
        for name in film.get("series", []):
            if not NOT_A_SERIES.search(name):
                parent.setdefault(name, name)
                join(film["imdbId"], name)

    for film in films:
        if film.get("title") in parent:
            join(film["imdbId"], film["title"])

    members = defaultdict(list)
    for film in films:
        members[root(film["imdbId"])].append(film["movieId"])
    return {film: group[0] for group in members.values() if len(group) > 1 for film in group}


def main() -> None:
    path = DATASET_DIR / "model" / WIKI_FILE
    if not path.exists():
        raise SystemExit("Run scripts/fetch_wikipedia.py first.")
    with path.open(encoding="utf-8") as lines:
        films = [json.loads(line) for line in lines]
    titles = {movie.id: movie.title for movie in load_dataset(DATASET_DIR / "model").movies}
    series = find_series([{**film, "title": titles.get(film["movieId"])} for film in films])
    for folder in (DATASET_DIR / name for name in FOLDERS):
        if (folder / "movies.csv").exists():
            with (folder / SERIES_FILE).open("w", newline="", encoding="utf-8") as file:
                csv.writer(file).writerows([("movieId", "seriesId"), *series.items()])
    print(f"{len(series):,} films in {len(set(series.values())):,} series")


if __name__ == "__main__":
    main()
