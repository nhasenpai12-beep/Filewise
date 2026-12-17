"""RAG search and the chat tool loop, with a scripted fake Claude client (no network, no cost)."""

import json
from types import SimpleNamespace as Obj

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.data import load_dataset
from app.main import create_app
from app.rag.documents import load_details
from app.rag.index import Filters, SearchIndex
from tests.test_api import AUTH, MOVIES, RATINGS, TAGS, TOKEN

DETAILS = [
    {"movieId": "1", "overview": "Astronauts cross a wormhole.", "runtime": 160, "directors": ["Ana Director"], "cast": ["Star A"], "keywords": ["wormhole"]},
    {"movieId": "2", "overview": "A crew is stranded on Mars.", "runtime": 95, "keywords": ["mars"]},
    {"movieId": "4", "overview": "Two strangers fall in love in Paris.", "runtime": 100, "keywords": ["paris", "romance"]},
]


@pytest.fixture
def data_dir(tmp_path):
    (tmp_path / "movies.csv").write_text(MOVIES)
    (tmp_path / "ratings.csv").write_text(RATINGS)
    (tmp_path / "tags.csv").write_text(TAGS)
    (tmp_path / "tmdb_details.jsonl").write_text("\n".join(json.dumps(d) for d in DETAILS))
    return tmp_path


class WordEmbedder:
    """Tiny stand-in for the real embedding model: one dimension per word."""

    WORDS = ["space", "wormhole", "mars", "love", "paris", "romance", "romantic"]

    def encode(self, texts):
        return np.array([[t.lower().count(w) + 1e-3 for w in self.WORDS] for t in texts])


# ---------- retrieval ----------


def test_documents_include_tmdb_details(data_dir):
    index = SearchIndex(load_dataset(data_dir), load_details(data_dir))
    doc = index.documents[0]
    assert "Space One (2001)" in doc and "160 min" in doc and "Dir. Ana Director" in doc
    assert "Overview: Astronauts cross a wormhole." in doc and "Viewer tags: space" in doc


def test_keyword_search_and_filters(data_dir):
    data = load_dataset(data_dir)
    index = SearchIndex(data, load_details(data_dir))
    ids = lambda rows: [data.movies[r].id for r in rows]  # noqa: E731
    assert ids(index.search("wormhole")) == ["1"]
    assert "1" not in ids(index.search("space", Filters(max_runtime=120)))
    assert ids(index.search("space", Filters(year_max=2001))) == ["1"]
    assert ids(index.search("space", Filters(genres=["Romance"]))) == []
    assert "3" not in ids(index.search("space"))  # only 2 ratings: too obscure


def test_semantic_search_finds_meaning_and_caches(data_dir):
    data = load_dataset(data_dir)
    index = SearchIndex(data, load_details(data_dir), WordEmbedder(), cache_dir=data_dir)
    rows = index.search("a romantic film", mode="semantic", limit=1)
    assert data.movies[rows[0]].id == "4"
    assert list(data_dir.glob("embeddings-*.npy"))


# ---------- chat loop ----------


class FakeStream:
    def __init__(self, texts, message):
        self.texts, self.message = texts, message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for text in self.texts:
            yield Obj(type="text", text=text)

    def get_final_message(self):
        return self.message


class FakeClient:
    def __init__(self, *turns):
        self.turns = list(turns)
        self.calls = []
        self.beta = Obj(messages=Obj(stream=self.stream))

    def stream(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        texts, message = self.turns.pop(0)
        return FakeStream(texts, message)


def tool_turn(name, tool_input):
    block = Obj(type="tool_use", id="toolu_1", name=name, input=tool_input)
    return [], Obj(stop_reason="tool_use", content=[block])


def text_turn(*texts):
    return list(texts), Obj(stop_reason="end_turn", content=[Obj(type="text", text="".join(texts))])


def run_chat(data_dir, client, body):
    app = create_app(data_dir, token=TOKEN, min_ratings=1, embedder=None, chat_client=client)
    with TestClient(app) as test_client:
        response = test_client.post("/chat", json=body, headers=AUTH)
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.split("\n\n") if line.startswith("data: ")]
    return events


def test_chat_searches_then_answers_with_citations(data_dir):
    client = FakeClient(
        tool_turn("search_movies", {"query": "wormhole"}),
        text_turn("Try ", "[[movie:1]]."),
    )
    events = run_chat(data_dir, client, {"messages": [{"role": "user", "content": "space epic?"}]})

    assert "".join(e["text"] for e in events if e["type"] == "text") == "Try [[movie:1]]."
    movies = [m["id"] for e in events if e["type"] == "movies" for m in e["movies"]]
    assert "1" in movies
    assert events[-1] == {"type": "done"}
    statuses = [e["message"] for e in events if e["type"] == "status"]
    assert statuses and "wormhole" in statuses[0]  # the visitor sees what's being searched

    tool_result = client.calls[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and not tool_result["is_error"]
    assert "[[movie:1]] Space One (2001)" in tool_result["content"]
    assert client.calls[0]["model"] == "claude-opus-5-5"
    assert client.calls[0]["output_config"] == {"effort": "low"}


def test_chat_passes_ratings_and_uses_recommender(data_dir):
    client = FakeClient(
        tool_turn("recommend_similar", {"movie_id": "1", "method": "collaborative"}),
        text_turn("Here you go."),
    )
    body = {
        "messages": [{"role": "user", "content": "more like Space One"}],
        "ratings": [{"movieId": "2", "rating": 5}],
    }
    run_chat(data_dir, client, body)
    first = client.calls[0]["messages"]
    assert first[-1]["role"] == "system" and "[[movie:2]] The Space Two: 5★" in first[-1]["content"]
    result = client.calls[1]["messages"][-1]["content"][0]["content"]
    assert "[[movie:4]]" in result and "[[movie:2]] The Space Two" not in result.split(":\n\n", 1)[1]


def test_invalid_tool_input_is_reported_to_claude(data_dir):
    client = FakeClient(tool_turn("search_movies", {"query": ""}), text_turn("Sorry."))
    run_chat(data_dir, client, {"messages": [{"role": "user", "content": "hi"}]})
    assert client.calls[1]["messages"][-1]["content"][0]["is_error"] is True


def test_refusal_becomes_a_friendly_error(data_dir):
    client = FakeClient(([], Obj(stop_reason="refusal", content=[])))
    events = run_chat(data_dir, client, {"messages": [{"role": "user", "content": "x"}]})
    assert any(e["type"] == "error" for e in events)


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)


def search_mode(data_dir, text, ratings=(), hidden=()):
    body = {"messages": [{"role": "user", "content": text}], "ratings": list(ratings), "hiddenMovieIds": list(hidden)}
    events = run_chat(data_dir, None, body)
    reply = "".join(e["text"] for e in events if e["type"] == "text")
    movies = [m["id"] for e in events if e["type"] == "movies" for m in e["movies"]]
    assert any(e["type"] == "notice" for e in events) and events[-1] == {"type": "done"}
    assert events[0]["type"] == "status"  # what it's doing, before the answer
    return reply, movies


def test_hidden_films_stay_out_of_the_chat(data_dir, no_key):
    for text in ("a film with a wormhole", "films like Space Two"):
        assert "1" in search_mode(data_dir, text)[1]
        assert "1" not in search_mode(data_dir, text, hidden=["1"])[1]


def test_without_key_chat_searches_the_catalog(data_dir, no_key):
    reply, movies = search_mode(data_dir, "a film with a wormhole")
    assert reply.startswith("Closest matches in the catalog:")
    assert "- [[movie:1]]: Astronauts cross a wormhole." in reply and "1" in movies


def test_without_key_like_a_title_uses_the_recommender(data_dir, no_key):
    reply, movies = search_mode(data_dir, "something like space one but funnier")
    assert reply.startswith("Films like [[movie:1]]:") and "[[movie:4]]" in reply


def test_without_key_my_ratings_starts_from_favourite(data_dir, no_key):
    reply, _ = search_mode(data_dir, "what should I watch based on my ratings?", [{"movieId": "1", "rating": 5}])
    assert reply.startswith("Picks based on your ratings, starting from [[movie:1]]:")


def test_filter_words_are_understood():
    from app.chat_search import read_filters

    filters, labels = read_filters("a funny heist movie from the 90s under 2 hours")
    assert (filters.year_min, filters.year_max, filters.max_runtime) == (1990, 1999, 120)
    assert filters.genres == ["Comedy", "Crime"] and labels == ["1990s", "under 120 min", "Comedy", "Crime"]
    assert read_filters("mind-bending films after 2010")[0].year_min == 2010


def test_chat_request_validation(data_dir):
    app = create_app(data_dir, token=TOKEN, min_ratings=1, embedder=None, chat_client=FakeClient())
    with TestClient(app) as client:
        post = lambda body: client.post("/chat", json=body, headers=AUTH).status_code  # noqa: E731
        assert post({"messages": [{"role": "assistant", "content": "hi"}]}) == 422
        assert post({"messages": [{"role": "user", "content": "x" * 1001}]}) == 422
        assert post({"messages": []}) == 422
        assert client.post("/chat", json={"messages": []}).status_code == 401


def test_filter_phrases_are_removed_from_the_search_words():
    from app.chat_search import search_words

    assert search_words("Mind-bending films from after 2010") == "Mind-bending films"
    assert search_words("a heist movie from the 90s under 2 hours") == "a heist movie"


def test_first_sentence_keeps_titles_like_mr():
    from app.chat_search import first_sentence

    assert first_sentence("The Fantastic Mr. Fox steals food. Then hides.") == "The Fantastic Mr. Fox steals food."
