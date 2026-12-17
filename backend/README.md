# Framewise recommender (backend)

A FastAPI service that serves movie search and recommendations from the MovieLens dataset. The Next.js frontend calls it through its own API routes. The browser never talks to this service directly.

## Set up (once)

```sh
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts\download_data.py   # MovieLens 32M, about 240 MB
.venv\Scripts\python scripts\train.py           # about 10 minutes, once
```

Copy `.env.example` to `.env` and set `RECOMMENDATION_API_TOKEN` to a long random string. Put the same value in the frontend's `.env.local`, together with `RECOMMENDATION_API_URL=http://127.0.0.1:8000`.

## Newer films, titles and likeness

The steps above give films up to 2023. These add about 4,650 more, mostly up to the end of 2025, and what makes "similar" mean similar. Run them in this order, and again after every `train.py`:

```sh
.venv\Scripts\python scripts\download_data.py letterboxd   # Letterboxd ratings and IMDb film lists, 590 MB
.venv\Scripts\python scripts\add_recent_films.py
.venv\Scripts\python scripts\add_titles.py                  # "Avengers: Endgame", not "Infinity War - Part II"
.venv\Scripts\python scripts\download_data.py ml-25m        # the tag genome, 250 MB
.venv\Scripts\python scripts\fetch_wikipedia.py             # plots and facts, about 40 minutes, can be resumed
.venv\Scripts\python scripts\build_series.py                # which films are sequels, seconds
.venv\Scripts\python scripts\build_profiles.py              # about 4 minutes
```

The IMDb and Letterboxd files are for personal, non-commercial use. Facts come from Wikidata (public domain) and plots from English Wikipedia (CC BY-SA 4.0); the text is only used to learn what a film is like and is never shown. Without these steps the server still works, with fewer films and weaker matches.

## Posters (optional)

1. Create a free account at themoviedb.org. Under Settings → API, copy either the API Key or the API Read Access Token.
2. Put it in `backend/.env` as `TMDB_API_KEY=...`.
3. Run `.venv\Scripts\python scripts\fetch_images.py`. It takes a few minutes for about 17,000 movies. You can stop it with Ctrl+C and run it again to continue.
4. Restart the backend.

The script saves image paths to `dataset/model/tmdb_images.csv`. Movies without images show a placeholder.

Keep the key in `backend/.env` after that: the running server also uses it.

## Film details and where to watch

`GET /movies/{id}/details?country=US` fills the popup that opens from a poster: description, cast, trailer (a YouTube id), similar films from our own model, and the services that have the film in that country. It asks TMDB when a film is opened, sends only the film's TMDB id, and keeps each answer in memory for 24 hours. Without a key, or when TMDB is down, it falls back to the saved details and says the watch listings are unavailable.

TMDB lists which services have a film but not direct links to it there, so the popup links to the film's TMDB watch page. The listings come from JustWatch, and TMDB requires crediting them.

## Filters and streaming services

`scripts\fetch_watch.py` collects which services stream which film, in every country, into `dataset/model/watch.npz`. Listings change all the time, so **run it again every week or two** and restart the backend. The site shows the date of the last run. A film with an unknown year or length is left out when that filter is on.

## Visitors' ratings, watchlists and hidden films

They are kept in a SQLite file, `backend/var/visitors.db` (or `VISITOR_DB`). There are no accounts: the frontend keeps a random ID in a cookie and sends it as `X-Visitor`. The database stores only a hash of it, with no name, email or IP address. Films marked "Not interested" are left out of every list and of the chat. Visitors can delete everything from the page, and are forgotten after a year away.

**Back this file up**, since nothing else can recreate it. Use `sqlite3 visitors.db ".backup copy.db"`, or copy the `var/` folder while the server is stopped.

## Chat assistant (RAG)

The "Ask Framewise" chat is Claude (`claude-opus-5-5`, low effort, streamed) with three read-only tools over our own data:

| Tool | What it does |
|---|---|
| `search_movies` | Hybrid search over one document per film (TMDB overview, cast, director, runtime, keywords + MovieLens genres, tags, rating). It combines keyword TF-IDF and `potion-base-8M` embeddings with Reciprocal Rank Fusion, with optional genre, year, runtime and rating filters. |
| `recommend_similar` | Runs the KNN / hybrid recommender from one film, using the viewer's ratings. |
| `get_movie_details` | The full document for one film. |

Claude cites films as `[[movie:ID]]`. The app only turns a citation into a poster card if a tool returned that film, so made-up films can't appear as cards.

Setup:

1. Add `ANTHROPIC_API_KEY=...` to `backend/.env`.
2. Run `.venv\Scripts\python scripts\fetch_details.py` once. It uses the same TMDB key as the posters, takes a few minutes, and can be stopped and resumed.
3. Restart the backend. On first start it downloads the small embedding model (about 30MB) and caches the document embeddings in `dataset/model/`.

Measure retrieval quality with `.venv\Scripts\python scripts\eval_retrieval.py`. It uses 80 MovieLens tags as test queries (e.g. "atmospheric", "superhero", "time travel"), removes the tags from the documents being searched, and checks whether search still finds the tagged films:

| Mode | Recall@10 | Hit@10 |
|---|---|---|
| Keyword (TF-IDF) | 0.072 | 38.8% |
| Semantic (embeddings) | 0.118 | 46.2% |
| Hybrid (RRF, keyword weight 0.5) | 0.115 | **53.8%** |

The keyword weight was tuned on this evaluation. At equal weights, hybrid recall fell to 0.094.

Without an `ANTHROPIC_API_KEY`, the chat runs in a free search mode (`app/chat_search.py`). There's no AI: it handles "like <film>" (the recommender), "based on my ratings", years, decades, runtimes and genre words (as filters), and hybrid search for everything else. Adding a key switches to the full AI chat with no code changes.

Each chat turn costs roughly $0.02–0.04. The frontend limits chat to 10 messages per minute per visitor.

## Run

```sh
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`127.0.0.1` keeps it reachable only from this computer. Interactive API docs are at http://127.0.0.1:8000/docs.

## Test

```sh
.venv\Scripts\python -m pytest
```

## How it recommends

The models learn from MovieLens 32M: about 32 million ratings from 200,000 viewers. From these, the catalog has the 12,191 films with at least 100 ratings; `add_recent_films.py` adds 4,651 that Letterboxd viewers rated. `scripts/train.py` learns once and writes a small `dataset/model/` folder; the server only reads that.

- **EASE** learns a weight between every pair of movies so that each viewer's films can be rebuilt from their other films. Liked films (4★+) count extra. It is trained twice: with heavy denoising, for visitors with few ratings, and with light denoising, for visitors with many.
- **KNN** links movies liked by the same people (cosine similarity between their sets of fans). Each movie you like votes for its neighbours.
- **Content** compares genres (70%) and viewer tags (30%) with the chosen movie.
- **Alike** compares mood, theme and style, using MovieLens' tag genome (1,128 scored tags per film) with fame and quality taken out. Films the genome leaves out get an estimated profile, from their genres, tags, Wikipedia article and the films liked by the same viewers. Hiding known profiles and estimating them without tags, as for newer films, gives a 0.79 match out of 1 (0.74 without the articles).
- **Reasons** name up to three themes two films share, from the hand-picked list in `app/themes.py`. A theme must clearly fit both. For films outside the genome themes are estimated too, and 93% of those shown are right.
- **Series:** a list holds at most two films of one series (`PER_SERIES`). This moved precision by 0.002 at most.

| Method | What it uses |
|---|---|
| Hybrid (default) | EASE + KNN, plus Content and Alike. KNN fades out, and EASE moves to its lightly denoised version, as you go from 0 to 50 ratings |
| Collaborative | EASE + KNN only |
| Content-based | Content and Alike, with a nudge for well-rated and better-known films |

- The input is the chosen movie plus everything you rated 4–5★. Lower ratings only hide that movie; counting them against similar movies didn't help.
- Raw popularity is deliberately not a signal. It scores well on paper but gives everyone the same famous movies. With few ratings, Hybrid does lift better-known films within its 200-film shortlist, but only up to a cap (20,000 ratings, or 4 times as many as the chosen movie has), and it holds superstars back, because fans of any film tend to like those too.
- We also tried a trained re-ranker (gradient boosting over all the scores). It scored higher (0.345 → 0.418 with 0 ratings, on the tuning viewers), but off-genre picks went from 8% to 23% and lists overlapped four times as much. Corrected for both, the gain was gone, so it isn't used.
- If the viewers' ratings say nothing about a movie, requests fall back to content-based and explain why in `fallbackReason`.
- A folder with a plain `ratings.csv` and no trained model (such as `ml-latest-small`, via `MOVIELENS_DIR`) also works: the server learns from it at startup.

- When the chosen film is from 2019 or later, Hybrid counts likeness 1.5 times as much (`ALIKE_WEIGHT_RECENT`). People who rate recent films tend to have all seen the same hits, so *Oppenheimer* used to lead to *Dune* rather than to *Frost/Nixon*.

## Evaluate

```sh
.venv\Scripts\python scripts\train.py --holdout            # a copy that has never seen 6,000 test viewers
.venv\Scripts\python scripts\evaluate.py --group tuning    # while changing settings
.venv\Scripts\python scripts\evaluate.py --group final     # only for the last check
```

Each test viewer plays a new visitor: the app gets one film they liked and some of their ratings, and a pick counts as a hit if it is one of their other liked films. Results of the move to MovieLens 32M for 2,947 final viewers, on the same cases ("shared" is how many of 10 films two visitors' lists have in common):

| Ratings given | Previous version (small dataset) | Now | Shared, before → now |
|---|---|---|---|
| 0 | 0.266 | **0.340** | 0.4 → 0.4 |
| 5 | 0.352 | **0.458** | 1.1 → 0.8 |
| 20 | 0.419 | **0.502** | 1.5 → 1.0 |
| 80% of their history | 0.255 | **0.335** | 1.4 → 0.6 |

The capped lift came later. On all 3,000 final viewers it moved 0 ratings from 0.339 to 0.350 and left the rest within 0.003, with the same overlap and off-genre share.

### Why Best match gave up some precision

Precision only asks "is this a film the viewer also liked?". Nearly everyone likes *Forrest Gump*, so recommending it for everything scores well and helps nobody. Best match used to do exactly that. It now puts likeness first, which lowers precision and makes the lists fit the chosen film. On 3,000 final viewers:

| Ratings given | Precision, before → now | Off-genre picks | Shared films |
|---|---|---|---|
| 0 | 0.350 → 0.224 | 8% → 3% | 0.4 → 0.1 |
| 5 | 0.460 → 0.361 | about 20% → 12% | 0.8 → 0.2 |
| 20 | 0.501 → 0.472 | about 25% → 19% | 1.0 → 0.5 |
| 80% of their history | 0.336 → 0.329 | about 26% → 23% | 0.6 → 0.5 |

Among the 600 best-known films, *Forrest Gump* appeared in 10.2% of the lists before and 2.5% with these settings. "Fans also liked" still gives the high-precision version. Similar style went from 0.068 to 0.112. The settings are the constants at the top of `app/recommenders/hybrid.py`; `ALIKE_WEIGHT` and `STAR_DAMPING` move the balance.

`scripts/evaluate_recent.py` checks the added films on 600 unseen Letterboxd viewers (first run `add_recent_films.py --holdout` and `build_profiles.py`). Having them available changes precision by -0.03 to +0.02. The one drop is for a visitor with no ratings who picks an added film (0.401 → 0.377). Counting likeness more for recent films costs some precision there as well: 0.421 → 0.389 with no ratings, 0.620 → 0.610 with 20.

With 0 ratings, always showing the most popular films scores slightly higher (0.359), but then every visitor sees the same list. Scores can't be compared between rows, because the number of hidden films differs.

MovieLens data: F. Maxwell Harper and Joseph A. Konstan, 2015. The MovieLens Datasets: History and Context. It may be used for research and education but not redistributed, which is why `dataset/` is not committed.
