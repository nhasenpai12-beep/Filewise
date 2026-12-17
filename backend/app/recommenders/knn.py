"""Collaborative filtering with k-nearest neighbours (item-based KNN).

Two movies are close when the same people liked both. Similarity is the cosine
between their sets of fans, with POPULARITY slightly above the plain cosine's
0.5 so well-known neighbours count a little more. Each movie the visitor likes
then "votes" for its nearest neighbours.
"""

from dataclasses import dataclass

import numpy as np
from scipy import sparse

POPULARITY = 0.55  # 0.5 = plain cosine; higher favours famous neighbours
MIN_FANS = 5  # only quote a fan percentage when it's based on this many people


def fit_knn(liked: np.ndarray, block: int = 2000) -> np.ndarray:
    n = len(liked)
    fans = np.maximum(np.diagonal(liked), 1).astype(np.float32)
    similarity = np.empty((n, n), np.float32)
    for a in range(0, n, block):
        part = np.array(liked[a : a + block], dtype=np.float32)
        part /= fans[a : a + block, None] ** POPULARITY
        part /= fans[None, :] ** (1 - POPULARITY)
        part[np.arange(len(part)), np.arange(a, a + len(part))] = 0  # not its own neighbour
        similarity[a : a + block] = part
    return similarity


@dataclass
class KnnScores:
    scores: np.ndarray  # one score per movie, higher is better
    sources: list[int]  # the liked movies that voted


class KnnModel:
    def __init__(
        self,
        similarity: sparse.csr_matrix,
        fan_share: sparse.csr_matrix,
        fan_count: sparse.csr_matrix,
    ):
        self.similarity = similarity
        self.fan_share = fan_share
        self.fan_count = fan_count

    def score(self, likes: list[int]) -> KnnScores | None:
        scores = np.asarray(self.similarity[likes].sum(axis=0)).ravel()
        return KnnScores(scores, likes) if scores.any() else None

    def reason(self, result: KnnScores, candidate: int, titles) -> str | None:
        """Why this movie got votes, quoting the liked movie that voted hardest."""
        votes = self.similarity[result.sources, [candidate] * len(result.sources)]
        votes = np.asarray(votes).ravel()
        if not votes.any():
            return None
        source = result.sources[int(np.argmax(votes))]
        if self.fan_count[source, candidate] >= MIN_FANS:
            return f"{self.fan_share[source, candidate]}% of {titles(source)} fans rated it 4★+"
        return f"Popular with {titles(source)} fans"
