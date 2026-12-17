"""EASE: a learned item-to-item model (Steck, 2019, "Embarrassingly Shallow Autoencoders").

KNN measures each pair of movies on its own. EASE fits one weight matrix so
that every viewer's movies can be rebuilt from their other movies, which also
accounts for overlaps (two near-identical sequels don't double-count).

Two additions to the basic recipe, both chosen by measuring on unseen viewers:
  LIKED_WEIGHT  a liked movie counts more than one that was only rated
  denoise       train as if this share of each viewer's movies were missing
                (Steck, 2020). High values suit visitors who gave few ratings.
"""

import numpy as np
from scipy import linalg, sparse

LIKED_WEIGHT = 10.0
L2_PER_VIEWER = 0.04  # regularisation, scaled so it suits any dataset size


def fit_ease(
    rated: np.ndarray, liked: np.ndarray, n_users: int, denoise: float, block: int = 2000
) -> np.ndarray:
    n = len(rated)
    gram = np.empty((n, n), np.float32)
    for a in range(0, n, block):
        gram[a : a + block] = rated[a : a + block]
        gram[a : a + block] += LIKED_WEIGHT * np.asarray(liked[a : a + block])
    diagonal = np.arange(n)
    gram[diagonal, diagonal] += (
        1 + L2_PER_VIEWER * n_users + denoise / (1 - denoise) * gram[diagonal, diagonal]
    )
    # Invert in place: factor, invert the lower half, then mirror it.
    factor, failed = linalg.lapack.spotrf(gram.T, lower=1, overwrite_a=1)
    if failed:
        raise RuntimeError("EASE training failed: the co-rating matrix is not positive definite")
    del gram
    weights, _ = linalg.lapack.spotri(factor, lower=1, overwrite_c=1)
    for a in range(0, n, block):
        b = min(a + block, n)
        corner = np.tril(weights[a:b, a:b])
        weights[a:b, a:b] = corner + np.tril(corner, -1).T
        weights[a:b, b:] = weights[b:, a:b].T
    weights /= -np.diagonal(weights).copy()[None, :]
    weights[diagonal, diagonal] = 0
    return weights


class EaseModel:
    def __init__(self, weights: sparse.csr_matrix):
        self.weights = weights

    def score(self, likes: list[int]) -> np.ndarray:
        """One score per movie, higher is better."""
        return np.asarray(self.weights[likes].sum(axis=0)).ravel()

    def because(self, likes: list[int], candidate: int) -> int | None:
        """The liked movie that pushed `candidate` up the most, if any did."""
        pushes = np.asarray(self.weights[likes, [candidate] * len(likes)]).ravel()
        return likes[int(np.argmax(pushes))] if len(pushes) and pushes.max() > 0 else None
