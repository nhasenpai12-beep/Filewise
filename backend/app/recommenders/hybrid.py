"""Choose a method, blend the scores, and build the ranked response.

Every model's scores are scaled so its best candidate gets 1, then mixed. The
mix shifts smoothly with how much the visitor has rated: with few ratings, the
strongly denoised EASE plus KNN; by MANY_RATINGS, the lightly denoised EASE
alone. Genres, tags and likeness (see alike.py) count at every level, to keep
picks close to the chosen movie.

Raw popularity is deliberately not a signal: it scores well on paper but gives
everyone the same famous movies. For visitors with few ratings, Best match
lifts better-known films within its own shortlist, but only up to a cap, and
holds superstars back: fans of any film tend to like those too, so it says
little that they liked them.
"""

from collections import Counter
from dataclasses import dataclass

import numpy as np

from ..data import Dataset
from ..filters import FilmFilter
from ..schemas import (
    Method,
    RecommendationItem,
    RecommendationRequest,
    RecommendationResponse,
)
from ..themes import SharedThemes
from .alike import AlikeModel
from .content import ContentModel
from .ease import EaseModel
from .knn import KnnModel, KnnScores
from .taste import LIKED, TasteModel, count_pairs, fit_taste

MIN_RATINGS = 10  # only recommend movies at least this many people rated
MANY_RATINGS = 50  # from this many ratings the mix stops changing
KNN_WEIGHT = 0.5  # next to EASE's 1, fading out towards MANY_RATINGS
CONTENT_WEIGHT = 0.3  # genres and tags
ALIKE_WEIGHT = 1.0  # mood, theme and style...
ALIKE_WEIGHT_MANY = 0.5  # ...and once there are MANY_RATINGS to go by
RECENT = 2019  # people who watch films from this year on tend to watch the same hits...
ALIKE_WEIGHT_RECENT = 1.5  # ...so what they also liked says less, and likeness more
ALIKE_HISTORY = 0.7  # share of that judged against everything the visitor liked
KNOWN_WEIGHT = 0.2  # lift for better-known films on the shortlist
KNOWN_CAP = 20_000  # being rated by more people than this adds nothing...
STAR_DAMPING = 0.5  # handicap for superstars, which fans of any film also like
KNOWN_VS_SEED = 4  # ...nor does being this many times better known than the seed
SHORTLIST = 200
PER_SERIES = 2  # how many films of one series a list may hold
STYLE_ALIKE = 2.0  # the same three for "Similar style", next to genres and tags
STYLE_QUALITY = 0.5
STYLE_KNOWN = 0.1
FALLBACK_REASON = (
    "Not enough viewer ratings overlap with this movie yet, so these picks "
    "are based on genres and tags instead."
)


class UnknownMovie(Exception):
    pass


@dataclass
class Ranking:
    applied: Method
    fallback: str | None
    rows: list[int]  # picked movies, best first
    likes: list[int]  # the chosen movies plus the visitor's well-rated movies
    knn: KnnScores | None


def newcomer_share(rating_count: int) -> float:
    """1 for a visitor with no ratings, falling to 0 at MANY_RATINGS."""
    return max(0.0, 1 - rating_count / MANY_RATINGS)


class Recommender:
    def __init__(
        self, data: Dataset, min_ratings: int = MIN_RATINGS, taste: TasteModel | None = None
    ):
        if taste is None:  # small dataset: learn from its ratings right now
            counts = count_pairs(data.user_idx, data.item_idx, data.rating, len(data.movies))
            taste = fit_taste(counts, data.n_users)
        if taste.knn.shape[0] != len(data.movies):
            raise ValueError("The trained model and movies.csv don't match. Run scripts/train.py.")
        self.data = data
        self.eligible = data.rating_count >= min_ratings
        self.content = ContentModel(data)
        self.alike = AlikeModel(data.profiles) if data.profiles is not None else None
        self.themes = SharedThemes(data.themes) if data.themes is not None else None
        self.knn = KnnModel(taste.knn, taste.fan_share, taste.fan_count)
        self.ease_few = EaseModel(taste.ease_few)
        self.ease_many = EaseModel(taste.ease_many)

    def rank(
        self,
        seeds: int | list[int],
        ratings: list[tuple[int, float]],
        method: Method,
        limit: int,
        exclude_rated: bool = True,
        allowed: np.ndarray | None = None,
        hidden: list[int] = [],
    ) -> Ranking:
        """The best movies for someone who chose `seeds`, among `allowed` ones if given."""
        seeds = [seeds] if isinstance(seeds, int) else list(seeds)
        candidates = self.eligible.copy()
        if allowed is not None:
            candidates &= allowed
        candidates[seeds] = False
        candidates[hidden] = False
        if exclude_rated:
            candidates[[row for row, _ in ratings]] = False
        likes = list(dict.fromkeys([*seeds, *(row for row, stars in ratings if stars >= LIKED)]))

        def scaled(scores: np.ndarray) -> np.ndarray:
            best = scores[candidates].max(initial=0)
            return scores / best if best > 0 else np.zeros(len(scores))

        content = np.mean([self.content.similarity(seed) for seed in seeds], axis=0)
        relevance, knn = None, None
        if method != "content_based":
            newcomer = newcomer_share(len(ratings))
            relevance = np.zeros(len(content))
            if newcomer > 0:
                knn = self.knn.score(likes)
                relevance += newcomer * scaled(self.ease_few.score(likes))
                if knn is not None:
                    relevance += newcomer * KNN_WEIGHT * scaled(knn.scores)
            if newcomer < 1:
                relevance += (1 - newcomer) * scaled(self.ease_many.score(likes))
            if not (relevance[candidates] > 0).any():
                relevance = None

        applied, fallback = method, None
        if relevance is None:
            applied = "content_based"
            fallback = FALLBACK_REASON if method != "content_based" else None
            relevance = content
            final = content + STYLE_ALIKE * self.likeness(seeds) + STYLE_QUALITY * self.data.quality
        elif method == "hybrid":
            share = newcomer_share(len(ratings))
            fame = np.maximum(self.data.reach / KNOWN_CAP, 1)
            relevance = relevance * fame ** (-STAR_DAMPING * share**2)
            relevance += CONTENT_WEIGHT * content
            recent = np.mean([(self.data.movies[seed].year or 0) >= RECENT for seed in seeds])
            alike = recent * ALIKE_WEIGHT_RECENT + (1 - recent) * ALIKE_WEIGHT
            weight = share * alike + (1 - share) * ALIKE_WEIGHT_MANY
            final = relevance + weight * self.likeness(seeds, likes)
        else:
            final = relevance.copy()

        final[~candidates | (relevance <= 0)] = -np.inf
        if applied == "hybrid":
            final = self.lift_known(final, seeds, KNOWN_WEIGHT * newcomer_share(len(ratings)) ** 2)
        elif applied == "content_based":
            final = self.lift_known(final, seeds, STYLE_KNOWN)
        order = np.argsort(-final, kind="stable")
        rows = self.without_extra_sequels(order[np.isfinite(final[order])], limit)
        return Ranking(applied, fallback, rows, likes, knn)

    def without_extra_sequels(self, order: np.ndarray, limit: int) -> list[int]:
        """The first `limit` movies, skipping a series once it has its share."""
        rows: list[int] = []
        seen: Counter[str] = Counter()
        for row in order.tolist():
            if len(rows) == limit:
                break
            series = self.data.series.get(self.data.movies[row].id)
            if series:
                seen[series] += 1
                if seen[series] > PER_SERIES:
                    continue
            rows.append(row)
        return rows

    def likeness(self, seeds: list[int], likes: list[int] | None = None) -> np.ndarray:
        """How much each movie resembles the chosen ones, and the visitor's other likes."""
        if self.alike is None:
            return np.zeros(len(self.data.movies))
        chosen = self.alike.score(seeds).mean(axis=1)
        if not likes or len(likes) == len(seeds):
            return chosen
        history = self.alike.score(likes).mean(axis=1)
        return (1 - ALIKE_HISTORY) * chosen + ALIKE_HISTORY * history

    def lift_known(self, final: np.ndarray, seeds: list[int], weight: float) -> np.ndarray:
        shortlist = np.argsort(-final, kind="stable")[:SHORTLIST]
        count = self.data.reach
        cap = min(KNOWN_CAP, KNOWN_VS_SEED * (count[seeds].max() + 1))
        lifted = np.full(len(final), -np.inf)
        lifted[shortlist] = final[shortlist] + weight * np.log1p(
            np.minimum(count[shortlist], cap)
        )
        return lifted

    def why(self, result: Ranking, row: int) -> str | None:
        """One sentence on why viewers' ratings put this movie on the list."""

        def title(movie: int) -> str:
            return self.data.movies[movie].title

        if result.knn is not None:
            reason = self.knn.reason(result.knn, row, title)
            if reason:
                return reason
        for model in (self.ease_many, self.ease_few):
            source = model.because(result.likes, row)
            if source is not None:
                return f"Liked by viewers who also liked {title(source)}"
        return None

    def in_common(self, seeds: list[int], row: int) -> str | None:
        """The moods and themes this movie shares with the closest chosen one."""
        if self.themes is None:
            return None
        shared = [(*self.themes.between(seed, row), seed) for seed in seeds]
        names, _, seed = max(shared, key=lambda item: item[1])
        source = f" with {self.data.movies[seed].title}" if len(seeds) > 1 else ""
        return f"In common{source}: {', '.join(names)}" if names else None

    def recommend(
        self, request: RecommendationRequest, film_filter: FilmFilter | None = None
    ) -> RecommendationResponse:
        unknown = [m for m in request.seed_movie_ids if m not in self.data.index_of]
        if unknown:
            raise UnknownMovie(unknown[0])
        seeds = [self.data.index_of[movie_id] for movie_id in request.seed_movie_ids]
        ratings = [
            (self.data.index_of[item.movie_id], item.rating)
            for item in request.ratings
            if item.movie_id in self.data.index_of
        ]
        result = self.rank(
            seeds,
            ratings,
            request.method,
            request.limit,
            request.exclude_rated,
            film_filter.allowed(request.filters) if film_filter else None,
            self.data.rows(request.hidden_movie_ids),
        )
        alike = [self.content.similarity(seed) for seed in seeds]

        items = []
        for rank, row in enumerate(result.rows, start=1):
            seed = seeds[int(np.argmax([scores[row] for scores in alike]))]
            common = self.in_common(seeds, row)
            if result.applied == "content_based":
                reasons = self.content.reasons(seed, row, common is None, len(seeds) > 1)
                reasons.append(common)
            elif result.applied == "collaborative":
                reasons = [self.why(result, row)]
            else:
                genres = self.content.reasons(seed, row, False, len(seeds) > 1)[:1]
                reasons = [common] if common else genres
                reasons.append(self.why(result, row))
            reasons = [reason for reason in reasons if reason]
            count = int(self.data.rating_count[row])
            reasons.append(f"Rated {self.data.average[row]:.1f}★ by {count:,} viewers")
            reasons = reasons[:3]
            if film_filter and request.filters.services:
                names = film_filter.listings.services_for(
                    request.filters.country, row, request.filters.services
                )
                reasons.insert(0, f"On {' and '.join(names[:2])}")
            items.append(
                RecommendationItem(movie=self.data.movies[row], rank=rank, reasons=reasons)
            )

        return RecommendationResponse(
            seed_movies=[self.data.movies[seed] for seed in seeds],
            requested_method=request.method,
            applied_method=result.applied,
            fallback_reason=result.fallback,
            items=items,
        )
