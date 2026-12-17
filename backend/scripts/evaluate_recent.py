"""Does adding the newer films help people who watch them?

Needs `scripts/add_recent_films.py --holdout` first. Plays 600 Letterboxd
viewers the model never saw, the same way as evaluate.py, once with the added
films available and once without.

    .venv\\Scripts\\python scripts\\evaluate_recent.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import load_dataset  # noqa: E402
from app.main import MODEL_FILE  # noqa: E402
from app.recommenders.hybrid import Recommender  # noqa: E402
from app.recommenders.taste import TasteModel  # noqa: E402
from add_recent_films import HOLDOUT  # noqa: E402
from evaluate import TOP_N  # noqa: E402

GIVEN = (0, 5, 20)


def load_cases(only_new_seed: bool, is_new: np.ndarray) -> dict[int, list]:
    with np.load(HOLDOUT / "viewers.npz") as file:
        people = file["viewers"]
        order = np.argsort(file["user"], kind="stable")
        user, film, rating = (file[k][order] for k in ("user", "film", "rating"))
    rng = np.random.default_rng(1)
    cases = {given: [] for given in GIVEN}
    for person in people:
        low, high = np.searchsorted(user, [person, person + 1])
        shuffled = low + rng.permutation(high - low)
        films, stars = film[shuffled], rating[shuffled]
        seeds = np.flatnonzero((stars >= 4) & (is_new[films] == only_new_seed))
        if len(seeds) == 0 or (stars >= 4).sum() < 10:
            continue
        seed = seeds[0]
        rest, rest_stars = np.delete(films, seed), np.delete(stars, seed)
        for given in GIVEN:
            shown = list(zip(rest[:given].tolist(), rest_stars[:given].tolist()))
            hidden = set(rest[given:][rest_stars[given:] >= 4].tolist())
            cases[given].append((int(films[seed]), shown, hidden))
    return cases


def main() -> None:
    data = load_dataset(HOLDOUT)
    recommender = Recommender(data, taste=TasteModel.load(HOLDOUT / MODEL_FILE))
    everything = recommender.eligible
    is_new = np.array([movie.id.startswith("tt") for movie in data.movies])
    for only_new in (False, True):
        print(f"\nChosen film is {'an added one' if only_new else 'one we already had'}")
        for given, cases in load_cases(only_new, is_new).items():
            line = f"  {given:>2} ratings ({len(cases)} viewers):"
            for label, eligible in (("without", everything & ~is_new), ("with", everything)):
                recommender.eligible = eligible
                hits, new = [], []
                for seed, shown, hidden in cases:
                    rows = recommender.rank(seed, shown, "hybrid", TOP_N).rows
                    hits.append(len(hidden & set(rows)) / TOP_N)
                    new.append(sum(is_new[row] for row in rows))
                margin = 1.96 * np.std(hits) / len(hits) ** 0.5
                line += f"  {label} {np.mean(hits):.3f} ±{margin:.3f}"
            print(f"{line}  ({np.mean(new):.1f} of 10 picks are added films)", flush=True)


if __name__ == "__main__":
    main()
