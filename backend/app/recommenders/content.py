"""Content-based: movies are similar when they share genres and user tags."""

from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ..data import Dataset

GENRE_WEIGHT = 0.7
TAG_WEIGHT = 0.3
GENRE_LABELS = {"Sci-Fi": "Sci-fi", "Film-Noir": "Film noir", "Children": "Family"}


def _vectorize(documents: list[list[str]]):
    if not any(documents):
        return None
    vectorizer = TfidfVectorizer(analyzer=lambda tokens: tokens, sublinear_tf=True)
    return vectorizer.fit_transform(documents)


class ContentModel:
    def __init__(self, data: Dataset):
        self.data = data
        self.genres = _vectorize([movie.genres for movie in data.movies])
        self.tags = _vectorize(data.tags)

    def similarity(self, seed: int) -> np.ndarray:
        scores = np.zeros(len(self.data.movies))
        for matrix, weight in ((self.genres, GENRE_WEIGHT), (self.tags, TAG_WEIGHT)):
            if matrix is not None:
                scores += weight * (matrix @ matrix[seed].T).toarray().ravel()
        return scores

    def reasons(
        self, seed: int, candidate: int, include_tags: bool, name_seed: bool = False
    ) -> list[str]:
        seed_movie, movie = self.data.movies[seed], self.data.movies[candidate]
        reasons = []
        shared_genres = [g for g in movie.genres if g in seed_movie.genres]
        if shared_genres:
            names = [GENRE_LABELS.get(g, g) for g in shared_genres]
            noun = "genre" if len(names) == 1 else "genres"
            source = f" as {seed_movie.title}" if name_seed else ""
            reasons.append(f"Same {noun}{source}: {', '.join(names)}")
        if include_tags:
            seed_tags = set(self.data.tags[seed])
            common = Counter(t for t in self.data.tags[candidate] if t in seed_tags)
            top = [f"“{tag}”" for tag, _ in common.most_common(2)]
            if top:
                reasons.append(f"Tagged {', '.join(top)}")
        return reasons
