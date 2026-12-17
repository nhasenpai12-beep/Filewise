"""Build the details popup: what a film is about, who's in it, and where to watch it."""

import re

from .data import Dataset, image_url
from .rag.documents import MovieDetails
from .schemas import CastMember, MovieDetailsResponse, WatchOptions, WatchProvider
from .tmdb import TmdbClient

PHOTO_BASE = "https://image.tmdb.org/t/p/w185"
LOGO_BASE = "https://image.tmdb.org/t/p/w92"
WATCH_PAGE = "https://www.themoviedb.org/"
MAX_CAST = 10
YOUTUBE_KEY = re.compile(r"^[A-Za-z0-9_-]{11}$")
TRAILER_TYPES = ("Trailer", "Teaser")  # best first
# Later promos that TMDB also files as trailers: cinema re-runs, discs, reviews.
PROMO = re.compile(
    r"anniversary|re-?releas|back (in|to)|b&w|black (and|&) white|blu-?ray|dvd|own it|review|spot",
    re.IGNORECASE,
)


def providers(entries: list[dict] | None) -> list[WatchProvider]:
    ranked = sorted(entries or [], key=lambda p: p.get("display_priority", 999))
    unique = {p["provider_name"]: p for p in reversed(ranked) if p.get("provider_name")}
    return [
        WatchProvider(name=name, logo_url=image_url(LOGO_BASE, p.get("logo_path")))
        for name, p in reversed(unique.items())
    ]


def best_trailer(videos: list[dict] | None) -> str | None:
    """The YouTube id of the best trailer: a full one, not a later promo, in
    English, official, and the earliest of those (usually the original)."""
    usable = [
        video
        for video in videos or []
        if video.get("site") == "YouTube"
        and video.get("type") in TRAILER_TYPES
        and YOUTUBE_KEY.match(str(video.get("key") or ""))
    ]
    usable.sort(
        key=lambda video: (
            TRAILER_TYPES.index(video["type"]),
            bool(PROMO.search(str(video.get("name") or ""))),
            video.get("iso_639_1") != "en",
            not video.get("official"),
            str(video.get("published_at") or "9999"),
        )
    )
    return usable[0]["key"] if usable else None


def watch_options(listing: dict | None) -> WatchOptions | None:
    if not listing:
        return None
    link = str(listing.get("link") or "")
    options = WatchOptions(
        link=link if link.startswith(WATCH_PAGE) else None,
        stream=providers(listing.get("flatrate")),
        free=providers([*(listing.get("free") or []), *(listing.get("ads") or [])]),
        rent=providers(listing.get("rent")),
        buy=providers(listing.get("buy")),
    )
    has_any = options.stream or options.free or options.rent or options.buy
    return options if has_any else None


def movie_details(
    data: Dataset,
    row: int,
    saved: MovieDetails,
    similar: list[int],
    country: str,
    tmdb: TmdbClient,
) -> MovieDetailsResponse:
    movie = data.movies[row]
    tmdb_id = data.tmdb_ids.get(movie.id)
    live = tmdb.movie(tmdb_id) if tmdb_id else None
    response = MovieDetailsResponse(
        movie=movie,
        average=round(float(data.average[row]), 1) if data.rating_count[row] else None,
        rating_count=int(data.rating_count[row]),
        similar=[data.movies[other] for other in similar],
        country=country,
        overview=saved.overview or None,
        tagline=saved.tagline or None,
        runtime=saved.runtime,
        directors=saved.directors,
        cast=[CastMember(name=name) for name in saved.cast],
        watch_status="unavailable",
    )
    if live is None:
        return response

    credits = live.get("credits") or {}
    cast = sorted(credits.get("cast") or [], key=lambda person: person.get("order", 999))
    response.cast = [
        CastMember(
            name=person["name"],
            character=person.get("character") or None,
            photo_url=image_url(PHOTO_BASE, person.get("profile_path")),
        )
        for person in cast[:MAX_CAST]
        if person.get("name")
    ] or response.cast
    directors = [
        p["name"] for p in credits.get("crew") or [] if p.get("job") == "Director" and p.get("name")
    ]
    response.directors = directors[:3] or response.directors
    response.overview = live.get("overview") or response.overview
    response.tagline = live.get("tagline") or response.tagline
    response.runtime = live.get("runtime") or response.runtime

    response.trailer_key = best_trailer((live.get("videos") or {}).get("results"))

    listings = (live.get("watch/providers") or {}).get("results") or {}
    response.countries = sorted(code for code, entry in listings.items() if watch_options(entry))
    response.watch = watch_options(listings.get(country))
    response.watch_status = "available" if response.watch else "none"
    return response
