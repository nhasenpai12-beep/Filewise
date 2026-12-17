"""Request and response shapes. These mirror src/lib/types.ts in the frontend."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

Method = Literal["hybrid", "content_based", "collaborative"]


class CamelModel(BaseModel):
    # Python uses snake_case, the frontend uses camelCase: accept and send camelCase.
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Movie(CamelModel):
    id: str
    title: str
    year: int | None = None
    genres: list[str] = []
    poster_url: str | None = None
    backdrop_url: str | None = None


class Rating(CamelModel):
    movie_id: str = Field(min_length=1)
    rating: int = Field(ge=1, le=5)


class RecommendationFilters(CamelModel):
    genres: list[str] = Field(default_factory=list, max_length=20)  # any of these
    year_from: int | None = Field(default=None, ge=1870, le=2100)
    year_to: int | None = Field(default=None, ge=1870, le=2100)
    max_runtime: int | None = Field(default=None, ge=1, le=1000)  # minutes
    country: str = Field(default="US", pattern="^[A-Z]{2}$")  # where `services` applies
    services: list[str] = Field(default_factory=list, max_length=30)  # any of these


class RecommendationRequest(CamelModel):
    seed_movie_ids: list[str] = Field(min_length=1, max_length=3)
    method: Method
    limit: int = Field(default=4, ge=1, le=12)
    ratings: list[Rating] = Field(default_factory=list, max_length=500)
    exclude_rated: bool = True
    hidden_movie_ids: list[str] = Field(default_factory=list, max_length=500)  # never shown
    filters: RecommendationFilters = Field(default_factory=RecommendationFilters)

    @field_validator("seed_movie_ids")
    @classmethod
    def no_duplicate_seeds(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("The same movie was chosen twice")
        return ids

    @field_validator("ratings")
    @classmethod
    def no_duplicate_movies(cls, ratings: list[Rating]) -> list[Rating]:
        ids = [item.movie_id for item in ratings]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate ratings")
        return ratings


class RecommendationItem(CamelModel):
    movie: Movie
    rank: int
    reasons: list[str]


class RecommendationResponse(CamelModel):
    seed_movies: list[Movie]
    requested_method: Method
    applied_method: Method
    fallback_reason: str | None = None
    is_demo: bool = False
    items: list[RecommendationItem]


class SearchResponse(CamelModel):
    items: list[Movie]
    fuzzy: bool = False  # nothing matched exactly; these titles are only close


class StreamingService(CamelModel):
    name: str
    logo_url: str | None = None
    films: int


class ServicesResponse(CamelModel):
    country: str
    countries: list[str]
    checked: str | None = None  # the day the listings were collected
    services: list[StreamingService]


class SavedRating(CamelModel):
    movie: Movie
    rating: int


class SavedResponse(CamelModel):
    ratings: list[SavedRating] = []
    watchlist: list[Movie] = []
    hidden: list[Movie] = []


class Stars(CamelModel):
    rating: int = Field(ge=1, le=5)


class RatingImport(CamelModel):
    ratings: list[Rating] = Field(max_length=500)


class CastMember(CamelModel):
    name: str
    character: str | None = None
    photo_url: str | None = None


class WatchProvider(CamelModel):
    name: str
    logo_url: str | None = None


class WatchOptions(CamelModel):
    link: str | None = None  # TMDB's page for this film and country
    stream: list[WatchProvider] = []
    free: list[WatchProvider] = []
    rent: list[WatchProvider] = []
    buy: list[WatchProvider] = []


class MovieDetailsResponse(CamelModel):
    movie: Movie
    overview: str | None = None
    tagline: str | None = None
    runtime: int | None = None
    trailer_key: str | None = None  # a YouTube video id
    directors: list[str] = []
    cast: list[CastMember] = []
    average: float | None = None
    rating_count: int = 0
    similar: list[Movie] = []
    country: str
    countries: list[str] = []  # where this film has any listing
    # "none": no listing in this country. "unavailable": we couldn't ask TMDB.
    watch_status: Literal["available", "none", "unavailable"]
    watch: WatchOptions | None = None
