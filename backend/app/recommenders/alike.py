"""Alike: how much two films resemble each other in mood, theme and style.

Viewers' ratings say which films the same people like, which is not the same
thing: nearly everyone who likes any film also likes Forrest Gump. Each film
here has a profile built by scripts/build_profiles.py from over 1,000 scored
tags ("time travel", "feel-good", "twist ending"), with fame and quality taken out.
"""

import numpy as np

CLOSEST = 10  # a film is compared with its own closest few...
MIN_CLOSEST = 0.3  # ...unless even those have little in common with it
SHARPNESS = 3  # higher: only really similar films count
MAX_RATIO = 1.2


class AlikeModel:
    def __init__(self, profiles: np.ndarray):
        self.profiles = profiles

    def score(self, rows: list[int]) -> np.ndarray:
        """One column per given film: about 1 for its closest films, 0 for unrelated ones."""
        scores = np.maximum(self.profiles @ self.profiles[rows].T, 0)
        others = scores.copy()
        others[rows, np.arange(len(rows))] = 0  # a film is no neighbour of itself
        k = min(CLOSEST, len(others))
        closest = np.partition(others, -k, axis=0)[-k:].mean(axis=0)
        return np.minimum(scores / np.maximum(closest, MIN_CLOSEST), MAX_RATIO) ** SHARPNESS
