"""Measure how well search finds the right films: keyword vs semantic vs hybrid.

Test queries come from MovieLens viewer tags (e.g. "time travel", "dark comedy").
For each tag, the "right answers" are the films viewers gave that tag. To keep
the test fair, the tags are removed from the documents being searched, so
search has to find them through the overview, keywords, cast and genres.

    .venv\\Scripts\\python scripts\\eval_retrieval.py
"""

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import load_dataset  # noqa: E402
from app.rag.documents import load_details  # noqa: E402
from app.rag.index import MIN_SEARCH_RATINGS, SearchIndex, load_embedder  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[2] / "dataset" / "ml-latest-small"
TOP_K = 10
MIN_FILMS_PER_TAG = 5
MAX_QUERIES = 80


def main() -> None:
    data = load_dataset(DATA_DIR)
    details = load_details(DATA_DIR)
    print(f"{len(details)} films have TMDB details")
    index = SearchIndex(data, details, load_embedder(), cache_dir=None, include_tags=False)

    films_by_tag = defaultdict(set)
    for row, tags in enumerate(data.tags):
        if data.rating_count[row] >= MIN_SEARCH_RATINGS:
            for tag in set(tags):
                films_by_tag[tag].add(row)
    queries = sorted(
        ((tag, rows) for tag, rows in films_by_tag.items() if len(rows) >= MIN_FILMS_PER_TAG),
        key=lambda item: -len(item[1]),
    )[:MAX_QUERIES]
    print(f"{len(queries)} tag queries, e.g. {', '.join(t for t, _ in queries[:6])}\n")

    print(f"{'mode':<10}{'recall@10':>11}{'hit@10':>9}")
    for mode in ("keyword", "semantic", "hybrid"):
        recalls, hits = [], []
        for tag, relevant in queries:
            found = set(index.search(tag, limit=TOP_K, mode=mode)) & relevant
            recalls.append(len(found) / min(len(relevant), TOP_K))
            hits.append(bool(found))
        print(f"{mode:<10}{np.mean(recalls):>11.3f}{np.mean(hits):>9.1%}")


if __name__ == "__main__":
    main()
