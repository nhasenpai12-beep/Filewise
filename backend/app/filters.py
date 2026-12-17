"""Narrow recommendations down: genres, years, length, and what you can stream."""

from pathlib import Path

import numpy as np

from .data import Dataset, image_url
from .rag.documents import MovieDetails
from .schemas import RecommendationFilters, ServicesResponse, StreamingService

LOGO_BASE = "https://image.tmdb.org/t/p/w92"
TOP_SERVICES = 24
ADD_ONS = (" Amazon Channel", " Apple TV Channel", " Roku Premium Channel")  # sold inside another


class Listings:
    """Which services include which film, per country (written by scripts/fetch_watch.py)."""

    def __init__(self, path: Path, data: Dataset):
        self.n_films = len(data.movies)
        self.by_country: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.services: list[str] = []
        self.logos: list[str] = []
        self.checked: str | None = None
        if not path.exists():
            return
        with np.load(path) as file:
            row_of = np.array([data.index_of.get(film, -1) for film in file["films"].tolist()])
            rows, country, service = row_of[file["film"]], file["country"], file["service"]
            self.services = file["services"].tolist()
            self.logos = file["logos"].tolist()
            self.checked = str(file["checked"])
            for place, code in enumerate(file["countries"].tolist()):
                here = (country == place) & (rows >= 0)
                self.by_country[code] = (rows[here], service[here])

    def films_on(self, country: str, services: list[str]) -> np.ndarray:
        found = np.zeros(self.n_films, bool)
        if country in self.by_country:
            rows, service = self.by_country[country]
            wanted = [self.services.index(name) for name in services if name in self.services]
            found[rows[np.isin(service, wanted)]] = True
        return found

    def services_for(self, country: str, row: int, wanted: list[str]) -> list[str]:
        rows, service = self.by_country.get(country, (np.empty(0, int), np.empty(0, int)))
        names = {self.services[place] for place in service[rows == row]}
        return [name for name in wanted if name in names]

    def in_country(self, country: str) -> ServicesResponse:
        counts = np.zeros(len(self.services), int)
        if country in self.by_country:
            counts = np.bincount(self.by_country[country][1], minlength=len(self.services))
        top = [
            place
            for place in np.argsort(-counts, kind="stable")
            if counts[place] and not self.services[place].strip().endswith(ADD_ONS)
        ][:TOP_SERVICES]
        top.sort(key=lambda place: self.services[place].lower())  # easier to scan
        return ServicesResponse(
            country=country,
            countries=sorted(self.by_country),
            checked=self.checked,
            services=[
                StreamingService(
                    name=self.services[place],
                    logo_url=image_url(LOGO_BASE, self.logos[place]),
                    films=int(counts[place]),
                )
                for place in top
            ],
        )


class FilmFilter:
    def __init__(self, data: Dataset, details: list[MovieDetails], listings: Listings):
        self.genres = [set(movie.genres) for movie in data.movies]
        self.years = np.array([movie.year or 0 for movie in data.movies])
        self.runtimes = np.array([film.runtime or 0 for film in details])
        self.listings = listings

    def allowed(self, filters: RecommendationFilters) -> np.ndarray:
        """True for every film that fits. A film with an unknown year or length doesn't."""
        ok = np.ones(len(self.years), bool)
        if filters.genres:  # any of them: "Comedy or Horror"
            wanted = set(filters.genres)
            ok &= np.array([bool(wanted & genres) for genres in self.genres])
        if filters.year_from is not None:
            ok &= self.years >= filters.year_from
        if filters.year_to is not None:
            ok &= (self.years > 0) & (self.years <= filters.year_to)
        if filters.max_runtime is not None:
            ok &= (self.runtimes > 0) & (self.runtimes <= filters.max_runtime)
        if filters.services:
            ok &= self.listings.films_on(filters.country, filters.services)
        return ok
