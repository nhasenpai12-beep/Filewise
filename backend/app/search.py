"""Title search for the frontend's movie picker, forgiving about typos."""

import re
from difflib import SequenceMatcher

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .data import Dataset, fold
from .schemas import Movie

SHORTLIST = 80  # films compared letter by letter when nothing matches exactly
MIN_CLOSENESS = 0.72  # 1 = identical; below this it's a different title
FAME_NUDGE = 0.015  # between equally close titles, the better-known one wins


def plain(text: str) -> str:
    """Letters and digits only: 'spider-man: no way home' -> 'spider man no way home'."""
    return " ".join(re.sub(r"['’.]", "", text).replace("·", " ").translate(PUNCTUATION).split())


PUNCTUATION = {ord(char): " " for char in "-–—:,;!?&/()[]\"“”*+…"}


class TitleSearch:
    def __init__(self, data: Dataset):
        self.data = data
        # One entry per title, and some films have several. `film` says whose each one is.
        names = [
            (row, name)
            for row, (movie, others) in enumerate(zip(data.movies, data.other_titles))
            for name in (movie.title, *others)
        ]
        self.film = np.array([row for row, _ in names])
        self.texts = [fold(f"{name} {data.movies[row].year or ''}") for row, name in names]
        self.plain = [plain(text) for text in self.texts]
        self.joined = [text.replace(" ", "") for text in self.plain]
        # What typos are compared with: the title without its year.
        self.titles = [plain(fold(name)) for _, name in names]
        self.chunks = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3), dtype=np.float32)
        self.matrix = self.chunks.fit_transform([title or "-" for title in self.titles]).T.tocsr()
        self.fame = np.log10(1 + data.reach[self.film])

    def search(self, query: str, limit: int) -> tuple[list[Movie], bool]:
        """The best films, and whether they are only guesses at a misspelled title."""
        q = fold(query)
        if not q:
            rows = np.argsort(-self.data.reach, kind="stable")[:limit]
            return [self.data.movies[row] for row in rows], False
        rows = self._exact(q)
        fuzzy = not rows
        if fuzzy:
            rows = self._close(plain(q))
        return [self.data.movies[row] for row in rows[:limit]], fuzzy and bool(rows)

    def _exact(self, q: str) -> list[int]:
        spaced = plain(q)
        joined = spaced.replace(" ", "")
        matches: list[tuple[int, int, int]] = []
        for entry, text in enumerate(self.texts):
            position = text.find(q)
            if position < 0 and spaced:
                text = self.plain[entry]
                position = text.find(spaced)
            if position == 0:
                closeness = 0  # title starts with the query
            elif position > 0:
                # 1: a word in the title starts with it; 2: found inside a word
                closeness = 1 if text[position - 1] == " " else 2
            elif len(joined) >= 4 and self.joined[entry].startswith(joined):
                closeness = 1  # "spiderman" for "Spider-Man"
            else:
                continue
            row = int(self.film[entry])
            matches.append((closeness, -int(self.data.reach[row]), row))
        return list(dict.fromkeys(row for _, _, row in sorted(matches)))

    def _close(self, q: str) -> list[int]:
        q = re.sub(r"\s(?:19|20)\d\d$", "", q)
        if len(q) < 3:
            return []
        vector = self.chunks.transform([q])
        overlap = np.asarray((vector @ self.matrix).todense()).ravel()
        shortlist = np.argsort(-overlap, kind="stable")[:SHORTLIST]
        scored = []
        for entry in shortlist:
            if overlap[entry] <= 0:
                break
            closeness = self._closeness(q, self.titles[entry])
            if closeness >= MIN_CLOSENESS:
                scored.append((-closeness - FAME_NUDGE * self.fame[entry], int(self.film[entry])))
        return list(dict.fromkeys(row for _, row in sorted(scored)))

    @staticmethod
    def _closeness(q: str, title: str) -> float:
        """How alike they are, also trying the part of a long title someone may have typed."""
        words = title.split()
        size = len(q.split())
        parts = {title, title[: len(q)]}
        parts |= {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}
        best = max(SequenceMatcher(None, q, part).ratio() for part in parts if part)
        whole = SequenceMatcher(None, q, title).ratio()
        return 0.85 * best + 0.15 * whole
