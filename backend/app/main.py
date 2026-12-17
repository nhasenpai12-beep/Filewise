"""The web server: search, recommendations and chat for the Next.js frontend."""

import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import anthropic
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .chat import ChatRequest, ChatSession
from .chat_search import search_reply
from .data import load_dataset
from .filters import FilmFilter, Listings
from .movie_details import movie_details
from .rag.documents import load_details
from .rag.index import SearchIndex, load_embedder
from .recommenders.hybrid import MIN_RATINGS, Recommender, UnknownMovie
from .recommenders.taste import TasteModel
from .schemas import (
    MovieDetailsResponse,
    RatingImport,
    RecommendationRequest,
    RecommendationResponse,
    SavedRating,
    SavedResponse,
    SearchResponse,
    ServicesResponse,
    Stars,
)
from .search import TitleSearch
from .tmdb import TmdbClient
from .visitors import ListFull, VisitorStore

BACKEND_DIR = Path(__file__).resolve().parent.parent
MODEL_FILE = "model.npz"  # written by scripts/train.py
WATCH_FILE = "watch.npz"  # written by scripts/fetch_watch.py
SIMILAR_MOVIES = 6  # shown in the details popup
load_dotenv(BACKEND_DIR / ".env")
log = logging.getLogger("uvicorn.error")
# The random id the frontend keeps in a cookie for this browser.
Visitor = Annotated[str, Header(pattern=r"^[A-Za-z0-9_-]{43}$")]
FilmList = Literal["watchlist", "hidden"]


def create_app(
    data_dir: Path | None = None,
    token: str | None = None,
    min_ratings: int = MIN_RATINGS,
    embedder: object = "auto",
    chat_client: object | None = None,
    tmdb: TmdbClient | None = None,
    visitor_db: Path | str | None = None,
) -> FastAPI:
    data_dir = data_dir or Path(
        os.getenv("MOVIELENS_DIR", BACKEND_DIR.parent / "dataset" / "model")
    )
    token = token or os.getenv("RECOMMENDATION_API_TOKEN") or None
    tmdb = tmdb or TmdbClient(os.getenv("TMDB_API_KEY", ""))
    visitor_db = visitor_db or os.getenv("VISITOR_DB") or BACKEND_DIR / "var" / "visitors.db"
    state = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not (data_dir / "movies.csv").exists():
            raise RuntimeError(
                f"No movie data in {data_dir}. Run scripts/download_data.py, then scripts/train.py."
            )
        state["data"] = load_dataset(data_dir)
        model = data_dir / MODEL_FILE
        taste = TasteModel.load(model) if model.exists() else None
        state["recommender"] = Recommender(state["data"], min_ratings, taste)
        details = load_details(data_dir)
        state["index"] = SearchIndex(
            state["data"],
            details,
            load_embedder() if embedder == "auto" else embedder,
            cache_dir=data_dir,
        )
        state["search"] = TitleSearch(state["data"])
        listings = Listings(data_dir / WATCH_FILE, state["data"])
        state["filter"] = FilmFilter(state["data"], state["index"].details, listings)
        state["visitors"] = VisitorStore(visitor_db)
        log.info(
            "Loaded %d movies (%d with TMDB details)", len(state["data"].movies), len(details)
        )
        if token is None:
            log.warning("RECOMMENDATION_API_TOKEN is not set: requests are not checked")
        yield
        state["visitors"].close()

    app = FastAPI(title="Framewise recommender", lifespan=lifespan)

    def require_token(authorization: str | None = Header(default=None)) -> None:
        if token is None:
            return
        expected = f"Bearer {token}".encode()
        if authorization is None or not secrets.compare_digest(
            authorization.encode(), expected
        ):
            raise HTTPException(status_code=401, detail="Invalid or missing token")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get(
        "/movies",
        response_model=SearchResponse,
        response_model_exclude_none=True,
        dependencies=[Depends(require_token)],
    )
    def movies(
        q: str = Query("", max_length=200),
        limit: int = Query(10, ge=1, le=20),
    ) -> SearchResponse:
        items, fuzzy = state["search"].search(q, limit)
        return SearchResponse(items=items, fuzzy=fuzzy)

    @app.get(
        "/services",
        response_model=ServicesResponse,
        response_model_exclude_none=True,
        dependencies=[Depends(require_token)],
    )
    def services(country: str = Query("US", pattern="^[A-Z]{2}$")) -> ServicesResponse:
        return state["filter"].listings.in_country(country)

    @app.get(
        "/movies/{movie_id}/details",
        response_model=MovieDetailsResponse,
        response_model_exclude_none=True,
        dependencies=[Depends(require_token)],
    )
    def details(
        movie_id: str,
        country: str = Query("US", pattern="^[A-Z]{2}$"),
    ) -> MovieDetailsResponse:
        row = state["data"].index_of.get(movie_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Movie not found")
        similar = state["recommender"].rank(row, [], "hybrid", SIMILAR_MOVIES).rows
        return movie_details(
            state["data"], row, state["index"].details[row], similar, country, tmdb
        )

    @app.post(
        "/recommendations",
        response_model=RecommendationResponse,
        response_model_exclude_none=True,
        dependencies=[Depends(require_token)],
    )
    def recommendations(request: RecommendationRequest) -> RecommendationResponse:
        try:
            return state["recommender"].recommend(request, state["filter"])
        except UnknownMovie:
            raise HTTPException(status_code=404, detail="Movie not found")

    def known_movie(movie_id: str) -> str:
        if movie_id not in state["data"].index_of:
            raise HTTPException(status_code=404, detail="Movie not found")
        return movie_id

    def saved(visitor: str) -> SavedResponse:
        ratings, *lists = state["visitors"].saved(visitor)
        data = state["data"]
        watchlist, hidden = (
            [data.movies[data.index_of[m]] for m in films if m in data.index_of] for films in lists
        )
        return SavedResponse(  # films that have left the catalog are skipped
            ratings=[
                SavedRating(movie=data.movies[data.index_of[movie_id]], rating=stars)
                for movie_id, stars in ratings.items()
                if movie_id in data.index_of
            ],
            watchlist=watchlist,
            hidden=hidden,
        )

    me = APIRouter(prefix="/me", dependencies=[Depends(require_token)])

    @me.get("", response_model=SavedResponse, response_model_exclude_none=True)
    def get_saved(x_visitor: Visitor) -> SavedResponse:
        return saved(x_visitor)

    @me.delete("", status_code=204)
    def forget_me(x_visitor: Visitor) -> None:
        state["visitors"].forget(x_visitor)

    @me.post("/ratings", response_model=SavedResponse, response_model_exclude_none=True)
    def import_ratings(x_visitor: Visitor, body: RatingImport) -> SavedResponse:
        """Bring along ratings a browser kept for itself before there was a database."""
        ratings = {
            r.movie_id: r.rating for r in body.ratings if r.movie_id in state["data"].index_of
        }
        state["visitors"].rate(x_visitor, ratings, replace=False)
        return saved(x_visitor)

    @me.put("/ratings/{movie_id}", status_code=204)
    def rate(x_visitor: Visitor, body: Stars, movie_id: str = Depends(known_movie)) -> None:
        state["visitors"].rate(x_visitor, {movie_id: body.rating})

    @me.delete("/ratings/{movie_id}", status_code=204)
    def unrate(x_visitor: Visitor, movie_id: str) -> None:
        state["visitors"].remove(x_visitor, "ratings", movie_id)

    @me.put("/{name}/{movie_id}", status_code=204)
    def add_to_list(x_visitor: Visitor, name: FilmList, movie_id: str = Depends(known_movie)) -> None:
        state["visitors"].add(x_visitor, name, movie_id)

    @me.delete("/{name}/{movie_id}", status_code=204)
    def remove_from_list(x_visitor: Visitor, name: FilmList, movie_id: str) -> None:
        state["visitors"].remove(x_visitor, name, movie_id)

    app.include_router(me)

    @app.exception_handler(ListFull)
    def list_full(request: Request, error: ListFull) -> JSONResponse:
        return JSONResponse({"detail": "That list is full"}, status_code=409)

    @app.post("/chat", dependencies=[Depends(require_token)])
    def chat(request: ChatRequest) -> StreamingResponse:
        has_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
        if chat_client is None and not has_key:
            events = search_reply(
                state["data"], state["index"], state["recommender"], request
            )
        else:
            if "client" not in state:
                state["client"] = chat_client or anthropic.Anthropic()
            events = ChatSession(
                state["client"], state["data"], state["index"], state["recommender"], request
            ).stream()
        return StreamingResponse(
            events,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


app = create_app()
