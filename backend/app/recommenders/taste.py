"""Learn which movies go together from who rated and who liked what.

Everything KNN and EASE need comes from three movie-by-movie counts:
  rated[i, j]       how many viewers rated both i and j
  liked[i, j]       how many viewers liked both (LIKED stars or more)
  liked_rated[i, j] how many of i's fans rated j at all
The trained result keeps only each movie's strongest links, so it loads fast.
It is built once by scripts/train.py (or on the fly for small datasets).
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import sparse

from .ease import fit_ease
from .knn import fit_knn

LIKED = 4.0
LINKS = 300  # links kept per movie; keeping all of them scored the same
BLOCK = 2000  # movies handled at a time, to keep memory low


@dataclass
class TasteModel:
    """Sparse movie-by-movie matrices: row = a movie you like, column = a candidate."""

    knn: sparse.csr_matrix
    fan_share: sparse.csr_matrix  # % of the row movie's fans who liked the column movie
    fan_count: sparse.csr_matrix  # how many fans that percentage is based on
    ease_few: sparse.csr_matrix  # for visitors with few ratings
    ease_many: sparse.csr_matrix  # for visitors with many

    def save(self, path: Path) -> None:
        arrays = {}
        for name, matrix in vars(self).items():
            arrays |= {
                f"{name}_data": matrix.data,
                f"{name}_indices": matrix.indices,
                f"{name}_indptr": matrix.indptr,
            }
        np.savez_compressed(path, n=self.knn.shape[0], **arrays)

    @classmethod
    def load(cls, path: Path) -> "TasteModel":
        with np.load(path) as file:
            n = int(file["n"])
            return cls(**{
                name: sparse.csr_matrix(
                    (file[f"{name}_data"], file[f"{name}_indices"], file[f"{name}_indptr"]), (n, n)
                )
                for name in cls.__dataclass_fields__
            })


def count_pairs(
    user_idx: np.ndarray,
    item_idx: np.ndarray,
    rating: np.ndarray,
    n_movies: int,
    workdir: Path | None = None,
    batch: int = 6000,
) -> dict[str, np.ndarray]:
    """The three counts above. With `workdir` they live on disk instead of in memory."""
    order = np.argsort(user_idx, kind="stable")
    user, item, stars = user_idx[order], item_idx[order], rating[order]
    _, user = np.unique(user, return_inverse=True)
    n_users = int(user.max()) + 1 if len(user) else 0
    shape = (n_movies, n_movies)
    counts = {
        name: np.lib.format.open_memmap(workdir / f"{name}.npy", "w+", np.float32, shape)
        if workdir
        else np.zeros(shape, np.float32)
        for name in ("rated", "liked", "liked_rated")
    }
    for start in range(0, n_users, batch):
        low, high = np.searchsorted(user, [start, start + batch])
        size = min(batch, n_users - start)
        rated = np.zeros((size, n_movies), np.float32)
        rated[user[low:high] - start, item[low:high]] = 1
        liked = np.zeros_like(rated)
        liked[user[low:high] - start, item[low:high]] = stars[low:high] >= LIKED
        for name, left, right in (
            ("rated", rated, rated), ("liked", liked, liked), ("liked_rated", liked, rated)
        ):
            for a in range(0, n_movies, BLOCK):
                counts[name][a : a + BLOCK] += left[:, a : a + BLOCK].T @ right
        if workdir:
            print(f"  counted {start + size:,} of {n_users:,} viewers", flush=True)
    return counts


def strongest(matrix: np.ndarray, links: int = LINKS) -> sparse.csr_matrix:
    """Keep each row's largest values (by size, so strong negatives stay too)."""
    n = matrix.shape[1]
    parts = []
    for a in range(0, n, BLOCK):
        block = np.array(matrix[a : a + BLOCK], dtype=np.float32)
        if links < n:
            size = np.abs(block)
            block[size < -np.partition(-size, links - 1, axis=1)[:, links - 1 : links]] = 0
        parts.append(sparse.csr_matrix(block))
    return sparse.vstack(parts, format="csr")


def fit_taste(counts: dict[str, np.ndarray], n_users: int) -> TasteModel:
    n = len(counts["liked"])
    knn = strongest(fit_knn(counts["liked"]))

    # For the links KNN uses, remember what share of fans agreed.
    rows = np.repeat(np.arange(n), np.diff(knn.indptr))
    both, seen = np.empty(knn.nnz, np.float32), np.empty(knn.nnz, np.float32)
    for a in range(0, n, BLOCK):
        low, high = np.searchsorted(rows, [a, a + BLOCK])
        at = (rows[low:high] - a, knn.indices[low:high])
        both[low:high] = np.asarray(counts["liked"][a : a + BLOCK])[at]
        seen[low:high] = np.asarray(counts["liked_rated"][a : a + BLOCK])[at]
    share = np.rint(100 * both / np.maximum(seen, 1)).astype(np.uint8)

    def like_knn(values):
        return sparse.csr_matrix((values, knn.indices.copy(), knn.indptr.copy()), knn.shape)

    return TasteModel(
        knn=knn,
        fan_share=like_knn(share),
        fan_count=like_knn(seen.astype(np.int32)),
        ease_few=strongest(fit_ease(counts["rated"], counts["liked"], n_users, denoise=0.9)),
        ease_many=strongest(fit_ease(counts["rated"], counts["liked"], n_users, denoise=0.33)),
    )
