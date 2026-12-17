"""Free chat mode used when no Anthropic API key is set: no AI, just our own catalog.

It reads a few common patterns from the message ("like Interstellar", "based on
my ratings", "after 2010", "90s", "under 2 hours", "funny") and answers with
the recommender or hybrid search. Replies use the same events and
[[movie:ID]] citations as the AI chat, so the frontend treats both the same.
"""

import re
from collections.abc import Iterator

from .chat import ChatRequest, sse
from .data import Dataset, fold
from .rag.index import Filters, SearchIndex
from .recommenders.hybrid import Recommender
from .schemas import Movie

RESULTS = 6
NOTICE = "AI answers are off, so this is a direct catalog search. Add an Anthropic API key to chat."

GENRE_WORDS = {
    "Comedy": r"funny|comed(y|ies)|hilarious|laugh",
    "Horror": r"horror|scary|frightening",
    "Romance": r"romantic|romance|love story",
    "Animation": r"animated|animation|cartoon",
    "Documentary": r"documentar(y|ies)",
    "Sci-Fi": r"sci-?fi|science fiction",
    "Thriller": r"thriller|suspense",
    "War": r"\bwar\b",
    "Western": r"western",
    "Musical": r"musical",
    "Crime": r"crime|heist|gangster|mafia",
    "Mystery": r"mystery|whodunit",
    "Fantasy": r"fantasy",
    "Children": r"family|for kids|children",
}


AFTER = r"\b(?:from\s+)?(?:after|since|newer than)\s+((?:19|20)\d\d)\b"
BEFORE = r"\b(?:from\s+)?(?:before|older than)\s+((?:19|20)\d\d)\b"
DECADE = r"\b(?:from\s+)?(?:the\s+)?(19|20)?(\d)0s\b"
RUNTIME = r"\bunder\s+(\d+(?:\.\d+)?)\s*(hours?|hrs?|h\b|minutes?|mins?)"


def search_words(text: str) -> str:
    """The message without the date and length phrases, which are filters, not topics."""
    for pattern in (AFTER, BEFORE, DECADE, RUNTIME):
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def read_filters(text: str) -> tuple[Filters, list[str]]:
    filters, labels = Filters(), []
    lower = text.lower()
    if match := re.search(AFTER, lower):
        filters.year_min = int(match.group(1))
        labels.append(f"{filters.year_min}+")
    if match := re.search(BEFORE, lower):
        filters.year_max = int(match.group(1)) - 1
        labels.append(f"before {match.group(1)}")
    if match := re.search(DECADE, lower):
        century = match.group(1) or ("20" if match.group(2) in "012" else "19")
        filters.year_min = int(f"{century}{match.group(2)}0")
        filters.year_max = filters.year_min + 9
        labels.append(f"{filters.year_min}s")
    if match := re.search(RUNTIME, lower):
        amount = float(match.group(1))
        filters.max_runtime = int(amount * 60 if match.group(2).startswith("h") else amount)
        labels.append(f"under {filters.max_runtime} min")
    for genre, pattern in GENRE_WORDS.items():
        if re.search(pattern, lower):
            filters.genres.append(genre)
            labels.append(genre.replace("Children", "Family"))
    return filters, labels


def find_title(data: Dataset, text: str) -> int | None:
    """The film named after "like ..." in the message, if we can find it."""
    match = re.search(r"\b(?:like|similar to|more like)\s+(.+)", text, re.IGNORECASE)
    if not match:
        return None
    words = re.split(r"[,.!?;]| but | and | with ", match.group(1), maxsplit=1)[0].split()
    for size in range(min(len(words), 8), 0, -1):
        phrase = fold(" ".join(words[:size]))
        hits = [
            row
            for row, text in enumerate(data.search_text)
            if text.startswith(phrase) or text.startswith(f"the {phrase}")
        ]
        if hits:
            return max(hits, key=lambda row: data.rating_count[row])
    return None


def first_sentence(text: str, limit: int = 150) -> str:
    # Split after . ! ? but not after titles like "Mr." or "Dr.".
    end = r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bJr\.)(?<=[.!?])\s"
    sentence = re.split(end, text.strip(), maxsplit=1)[0]
    return sentence if len(sentence) <= limit else sentence[:limit].rsplit(" ", 1)[0] + "…"


def search_reply(
    data: Dataset, index: SearchIndex, recommender: Recommender, request: ChatRequest
) -> Iterator[str]:
    text = request.messages[-1].content
    ratings = [
        (data.index_of[r.movie_id], r.rating) for r in request.ratings if r.movie_id in data.index_of
    ]
    hidden = data.rows(request.hidden_movie_ids)
    seen: dict[str, Movie] = {}

    seed = find_title(data, text)
    personal = re.search(r"\b(my ratings|i rated|i've rated|for me|my taste)\b", text, re.I)
    if seed is None and personal and ratings:
        seed = max(ratings, key=lambda item: item[1])[0]

    if seed is not None:
        yield sse({"type": "status", "message": f"Finding films like {data.movies[seed].title}"})
        rows = recommender.rank(seed, ratings, "hybrid", RESULTS, hidden=hidden).rows
        seen[data.movies[seed].id] = data.movies[seed]
        lead = "Picks based on your ratings, starting from" if personal and ratings else "Films like"
        header = f"{lead} [[movie:{data.movies[seed].id}]]:"
    else:
        filters, labels = read_filters(text)
        query = search_words(text) or text
        yield sse({"type": "status", "message": f"Searching {len(data.movies):,} films for “{query[:60]}”"})
        rows = index.search(query, filters, RESULTS, hidden)
        if not rows and labels:  # filters too strict: try the words alone
            rows, labels = index.search(query, None, RESULTS, hidden), []
        header = "Closest matches in the catalog" + (f" ({', '.join(labels)})" if labels else "") + ":"

    if not rows:
        yield sse({"type": "text", "text": "I couldn't find matching films. Try describing a plot, mood, actor or title."})
    else:
        lines = [header]
        for row in rows:
            movie = data.movies[row]
            seen[movie.id] = movie
            overview = index.details[row].overview
            lines.append(f"- [[movie:{movie.id}]]" + (f": {first_sentence(overview)}" if overview else ""))
        yield sse({"type": "text", "text": "\n".join(lines)})

    yield sse({"type": "movies", "movies": [m.model_dump(by_alias=True, exclude_none=True) for m in seen.values()]})
    yield sse({"type": "notice", "message": NOTICE})
    yield sse({"type": "done"})
