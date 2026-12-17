"""Turn each movie into one short text document: what search reads and what Claude reads."""

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..data import Dataset
from ..recommenders.content import GENRE_LABELS


@dataclass
class MovieDetails:
    overview: str = ""
    tagline: str = ""
    runtime: int | None = None
    directors: list[str] = field(default_factory=list)
    cast: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


def load_details(directory: Path) -> dict[str, MovieDetails]:
    path = directory / "tmdb_details.jsonl"
    if not path.exists():
        return {}
    details = {}
    with path.open(encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            row = json.loads(line)
            details[str(row["movieId"])] = MovieDetails(
                overview=str(row.get("overview") or ""),
                tagline=str(row.get("tagline") or ""),
                runtime=row.get("runtime") or None,
                directors=[str(x) for x in row.get("directors") or []],
                cast=[str(x) for x in row.get("cast") or []],
                keywords=[str(x) for x in row.get("keywords") or []],
            )
    return details


def top_tags(tags: list[str], limit: int) -> list[str]:
    return [tag for tag, _ in Counter(tags).most_common(limit)]


def build_document(
    data: Dataset,
    row: int,
    details: MovieDetails,
    *,
    include_tags: bool = True,
    overview_chars: int | None = None,
) -> str:
    movie = data.movies[row]
    header = [f"{movie.title} ({movie.year})" if movie.year else movie.title]
    if movie.genres:
        header.append(", ".join(GENRE_LABELS.get(g, g) for g in movie.genres))
    if details.runtime:
        header.append(f"{details.runtime} min")
    if details.directors:
        header.append("Dir. " + ", ".join(details.directors))
    lines = [" · ".join(header)]

    if details.cast:
        lines.append("Cast: " + ", ".join(details.cast))
    if details.tagline:
        lines.append(f"Tagline: {details.tagline}")
    if details.overview:
        overview = details.overview
        if overview_chars and len(overview) > overview_chars:
            overview = overview[:overview_chars].rsplit(" ", 1)[0] + "…"
        lines.append(f"Overview: {overview}")
    if details.keywords:
        lines.append("Keywords: " + ", ".join(details.keywords))
    if include_tags and data.tags[row]:
        lines.append("Viewer tags: " + ", ".join(top_tags(data.tags[row], 20)))
    count = int(data.rating_count[row])
    if count:
        lines.append(f"Rated {data.average[row]:.1f}★ by {count} MovieLens viewers")
    return "\n".join(lines)
