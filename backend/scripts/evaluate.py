"""Measure recommendations on viewers the model has never seen.

Needs `scripts/train.py --holdout` first. Each test viewer plays a new visitor:
one film they liked is the chosen movie, and the app also gets 0, 5, 20 or 80%
of their other ratings. A pick is a hit if it's among the liked films we hid.

precision  share of the 10 picks that were hits (a film the viewer never rated
           counts as a miss, so the true figure is higher)
hit rate   viewers with at least one hit
shared     films two random viewers' lists have in common (near 10 = everyone
           gets the same list)
off-genre  picks that share no genre with the chosen movie

Use --group tuning while changing settings. Keep --group final for the last check.

    .venv\\Scripts\\python scripts\\evaluate.py --group tuning
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import load_dataset  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.hybrid import Recommender  # noqa: E402
from app.recommenders.taste import TasteModel  # noqa: E402

HOLDOUT = Path(__file__).resolve().parents[2] / "dataset" / "model-holdout"
TOP_N = 10
SCENARIOS = {"0 ratings": 0, "5 ratings": 5, "20 ratings": 20, "long history": None}


def load_viewers(group: str) -> dict[str, list]:
    """Per scenario: (chosen film, [(film, stars)] given to the app, hidden liked films)."""
    with np.load(HOLDOUT / "viewers.npz") as file:
        people = file["viewers"]
        order = np.argsort(file["user"], kind="stable")
        user, film, rating = (file[k][order] for k in ("user", "film", "rating"))
    people = people[:3000] if group == "tuning" else people[3000:]
    rng = np.random.default_rng(1)
    cases = {name: [] for name in SCENARIOS}
    for person in people:
        low, high = np.searchsorted(user, [person, person + 1])
        shuffled = low + rng.permutation(high - low)
        films, stars = film[shuffled], rating[shuffled]
        seed = np.flatnonzero(stars >= 4)[0]
        films_left, stars_left = np.delete(films, seed), np.delete(stars, seed)
        for name, given in SCENARIOS.items():
            cut = int(0.8 * len(films_left)) if given is None else given
            hidden = films_left[cut:][stars_left[cut:] >= 4]
            shown = list(zip(films_left[:cut].tolist(), stars_left[:cut].tolist()))
            if len(hidden):
                cases[name].append((int(films[seed]), shown, set(hidden.tolist())))
    return cases


def score(cases: list, genres: list[set], pick) -> tuple[np.ndarray, float, float]:
    hits, off_genre, shown_count = [], [], np.zeros(len(genres))
    for seed, shown, hidden in cases:
        rows = pick(seed, shown)
        hits.append(len(hidden & set(rows)) / TOP_N)
        off_genre += [not genres[seed] & genres[row] for row in rows]
        shown_count[rows] += 1
    n = len(cases)
    shared = (shown_count * (shown_count - 1)).sum() / (n * (n - 1))
    return np.array(hits), shared, float(np.mean(off_genre))


def print_row(label: str, hits: np.ndarray, shared: float, off_genre: float) -> None:
    margin = 1.96 * hits.std() / len(hits) ** 0.5
    print(f"  {label:<22}{hits.mean():>8.3f} ±{margin:.3f}{(hits > 0).mean():>9.0%}"
          f"{shared:>9.1f}{off_genre:>11.0%}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--group", choices=["tuning", "final"], default="tuning")
    group = parser.parse_args().group
    if not (HOLDOUT / MODEL_FILE).exists():
        raise SystemExit("Run scripts/train.py --holdout first.")
    data = load_dataset(HOLDOUT)
    recommender = Recommender(data, taste=TasteModel.load(HOLDOUT / MODEL_FILE))
    genres = [set(movie.genres) for movie in data.movies]
    famous = np.argsort(-data.rating_count)

    def most_popular(seed, shown):
        seen = {seed, *(film for film, _ in shown)}
        return [int(row) for row in famous[: TOP_N + len(seen)] if row not in seen][:TOP_N]

    for name, cases in load_viewers(group).items():
        print(f"\n{name} ({len(cases)} viewers)")
        print(f"  {'method':<22}{'precision':>15}{'hit rate':>9}{'shared':>9}{'off-genre':>11}")
        print_row("most popular films", *score(cases, genres, most_popular))
        for method in ("content_based", "collaborative", "hybrid"):
            print_row(method, *score(
                cases, genres, lambda s, r: recommender.rank(s, r, method, TOP_N).rows
            ))


if __name__ == "__main__":
    main()
