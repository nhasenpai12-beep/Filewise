"""Hybrid search over the movie documents: keyword (TF-IDF) + embeddings, fused with RRF."""

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ..data import Dataset
from .documents import MovieDetails, build_document

EMBED_MODEL = "minishlab/potion-base-8M"
RRF_K = 60  # standard Reciprocal Rank Fusion constant
KEYWORD_WEIGHT = 0.5  # tuned with scripts/eval_retrieval.py: best hit rate, near-best recall
POOL = 200  # how deep each retriever's list goes before fusing
QUALITY_NUDGE = 0.002  # tiny tie-breaker toward well-rated films
MIN_SEARCH_RATINGS = 3  # skip films almost nobody rated
log = logging.getLogger("uvicorn.error")


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


def load_embedder() -> Embedder | None:
    try:
        from model2vec import StaticModel

        return StaticModel.from_pretrained(EMBED_MODEL)
    except Exception as error:  # offline, or the package is missing
        log.warning("Embeddings unavailable (%s): using keyword search only", error)
        return None


@dataclass
class Filters:
    genres: list[str] = field(default_factory=list)  # must have all of these
    year_min: int | None = None
    year_max: int | None = None
    max_runtime: int | None = None
    min_rating: float | None = None


class SearchIndex:
    def __init__(
        self,
        data: Dataset,
        details: dict[str, MovieDetails],
        embedder: Embedder | None = None,
        cache_dir: Path | None = None,
        include_tags: bool = True,
    ):
        self.data = data
        self.details = [details.get(movie.id, MovieDetails()) for movie in data.movies]
        self.documents = [
            build_document(data, row, self.details[row], include_tags=include_tags)
            for row in range(len(data.movies))
        ]
        self.keyword = TfidfVectorizer(
            sublinear_tf=True, stop_words="english", ngram_range=(1, 2), min_df=1
        )
        self.keyword_matrix = self.keyword.fit_transform(self.documents)
        self.embedder = embedder
        self.vectors = self._embed_documents(cache_dir) if embedder else None
        self.years = np.array([m.year or 0 for m in data.movies])
        self.runtimes = np.array([d.runtime or 0 for d in self.details])

    def _embed_documents(self, cache_dir: Path | None) -> np.ndarray:
        digest = hashlib.sha256(
            "\n\x00".join([EMBED_MODEL, *self.documents]).encode()
        ).hexdigest()[:16]
        cache = cache_dir / f"embeddings-{digest}.npy" if cache_dir else None
        if cache and cache.exists():
            return np.load(cache)
        vectors = self._normalize(self.embedder.encode(self.documents))
        if cache:
            np.save(cache, vectors)
        return vectors

    @staticmethod
    def _normalize(vectors) -> np.ndarray:
        vectors = np.asarray(vectors, dtype=np.float32)
        lengths = np.linalg.norm(vectors, axis=-1, keepdims=True)
        return vectors / np.maximum(lengths, 1e-9)

    def allowed(self, filters: Filters | None) -> np.ndarray:
        ok = self.data.rating_count >= MIN_SEARCH_RATINGS
        if not filters:
            return ok
        for genre in filters.genres:
            ok &= np.array([genre in m.genres for m in self.data.movies])
        if filters.year_min is not None:
            ok &= self.years >= filters.year_min
        if filters.year_max is not None:
            ok &= (self.years > 0) & (self.years <= filters.year_max)
        if filters.max_runtime is not None:
            ok &= (self.runtimes > 0) & (self.runtimes <= filters.max_runtime)
        if filters.min_rating is not None:
            ok &= self.data.average >= filters.min_rating
        return ok

    def search(
        self,
        query: str,
        filters: Filters | None = None,
        limit: int = 10,
        hidden: list[int] = [],
        mode: str = "hybrid",
    ) -> list[int]:
        allowed = self.allowed(filters)
        allowed[hidden] = False
        fused = np.zeros(len(self.documents))
        if mode in ("hybrid", "keyword"):
            scores = (self.keyword_matrix @ self.keyword.transform([query]).T).toarray().ravel()
            weight = KEYWORD_WEIGHT if self.vectors is not None and mode == "hybrid" else 1.0
            self._fuse(fused, scores, allowed & (scores > 0), weight)
        if mode in ("hybrid", "semantic") and self.vectors is not None:
            query_vector = self._normalize(self.embedder.encode([query]))[0]
            self._fuse(fused, self.vectors @ query_vector, allowed)
        fused[fused > 0] += QUALITY_NUDGE * self.data.quality[fused > 0]
        order = np.argsort(-fused, kind="stable")[:limit]
        return [int(row) for row in order if fused[row] > 0]

    @staticmethod
    def _fuse(
        fused: np.ndarray, scores: np.ndarray, mask: np.ndarray, weight: float = 1.0
    ) -> None:
        candidates = np.flatnonzero(mask)
        ranked = candidates[np.argsort(-scores[candidates], kind="stable")][:POOL]
        fused[ranked] += weight / (RRF_K + np.arange(1, len(ranked) + 1))
