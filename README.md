# Framewise

[![Backend tests](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/backend.yml/badge.svg?branch=develop)](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/backend.yml)
[![Frontend tests](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/frontend.yml/badge.svg?branch=develop)](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/frontend.yml)

A movie recommendation app: a Next.js App Router frontend (TypeScript, Tailwind CSS) and a Python recommendation service. Includes an accessible searchable movie selector, ranked recommendations, TMDB posters (original placeholder artwork in demo mode), filters (genre, years, length, streaming service), a watchlist, and ratings that shape the picks.

## Branches

The code is not on `main`. **Use `develop` to run the app.**

| Branch | What it holds |
|---|---|
| `main` | This README and the setup files |
| `develop` | The whole app, frontend and backend together |
| `frontend/movie-ui` | Frontend work, one feature per commit |
| `backend/recommender` | Backend work, one feature per commit |

```
frontend/   Next.js app (src/, public/, tests/, configs)
backend/    FastAPI recommendation and chat service
dataset/    Film data and the trained model (you download and build these)
```

## Try the demo

Needs [Node.js](https://nodejs.org) 20.9+ and [Bun](https://bun.sh). No data or keys.

```sh
git clone -b develop https://github.com/nhasenpai12-beep/Filewise.git
cd Filewise/frontend
bun install
bun dev
```

Open http://localhost:3000. The demo has a small film list, placeholder artwork and simple genre matching.

## Run the full app

Also needs Python (tested with 3.15). The film data may not be redistributed, so you download it and train the model once. That takes about 10 minutes after a 240 MB download.

**1. Backend**, from the `Filewise` folder:

```sh
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts\download_data.py
.venv\Scripts\python scripts\train.py
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On macOS and Linux, use `.venv/bin/python` and forward slashes.

**2. Frontend**, in a second terminal. Copy `frontend/.env.example` to `frontend/.env.local`, set `RECOMMENDATION_API_URL=http://127.0.0.1:8000` in it, then run `bun dev` in `frontend/`.

This gives films up to 2023, without posters. Newer films, better matching, posters, trailers, streaming services and the AI chat are extra steps, and some need a free or paid API key. They are in `backend/README.md` on `develop`.

## Recommendation service

Without configuration, the app shows clearly labeled demo results from a small MovieLens catalogue. The server ranks fixture films by shared genres. Hybrid and collaborative requests explicitly fall back to content-based results; ratings exclude films but do not simulate a trained preference model. Illustrations under `frontend/public/artwork/` are original SVG placeholders, not movie posters or stills. Fonts are bundled locally.

To protect the Python service with a password, put the same `RECOMMENDATION_API_TOKEN` in `backend/.env` and `frontend/.env.local`. Restart both after changing them. The configured app starts with an empty selection and forwards requests to:

- `GET {RECOMMENDATION_API_URL}/movies?q=title&limit=10`: `{ items: Movie[], fuzzy }` (`fuzzy`: only guesses at a misspelled title)
- `GET {RECOMMENDATION_API_URL}/services?country=US`: streaming services with listings there
- `GET/DELETE /me`, `POST /me/ratings`, `PUT/DELETE /me/ratings/{id}` and `/me/watchlist/{id}`: what one visitor saved, with their cookie's random ID in `X-Visitor`
- `POST {RECOMMENDATION_API_URL}/recommendations`: request and response schemas in `frontend/src/lib/types.ts`.

Requests include `seedMovieIds` (1 to 3), optional `filters`, `method`, `limit`, integer 1–5 `ratings`, and `excludeRated`. Responses include `seedMovies`, `requestedMethod`, `appliedMethod`, `fallbackReason`, `isDemo`, and ordered `items`, each with a movie, rank, and supported reasons. Methods are `hybrid`, `content_based`, and `collaborative`. The service owns ranking and cold-start decisions; method fallbacks must include a reason. Credentials remain server-side. Service errors surface in the UI and never silently switch to demo data.

Ratings and the watchlist are saved by the service under a random ID in an httpOnly cookie, made on the first save. Ratings kept in the browser by older versions are copied over once. In demo mode everything stays in browser storage. Changing inputs does not replace displayed results until submission; Retry resends the failed request.

## Tests

GitHub runs all of these on every push. In `backend/`, run `.venv\Scripts\python -m pytest`. In `frontend/`:

```sh
bun run lint
bun run typecheck
bun run test
bun run build
bun run test:e2e
```

Browser tests use installed Microsoft Edge through Playwright and start two production servers: port 3100 in demo mode, and 3101 in connected mode with test answers. They never reach the real backend. Run `bun run build` first. Change `channel` in `frontend/playwright.config.ts` if using another installed browser. Tests cover responsive widths, keyboard search, filters, the watchlist, saving and undoing, ratings, loading, retries, empty results, failed artwork, and search errors.

## Data and licences

Ratings come from MovieLens and, for newer films, Letterboxd, with film lists from IMDb. All are for non-commercial use, so this project is too. Facts come from Wikidata, plots from Wikipedia, and posters and details from TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB.
