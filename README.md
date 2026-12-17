# Framewise

A movie recommendation app: a Next.js App Router frontend (TypeScript, Tailwind CSS) and a Python recommendation service. Includes an accessible searchable movie selector, ranked recommendations, TMDB posters (original placeholder artwork in demo mode), filters (genre, years, length, streaming service), a watchlist, and ratings that shape the picks.

## Project layout

```
frontend/   Next.js app (src/, public/, tests/, configs)
backend/    FastAPI recommendation and chat service (see backend/README.md)
dataset/    MovieLens data, and model/ with the trained model and TMDB details (not committed)
```

## Run locally

Requires Node.js 20.9+ and Bun.

```sh
cd frontend
bun install
bun dev
```

Open http://localhost:3000. To run the production version, use `bun run build` followed by `bun start`.

## Recommendation service

Without configuration, the app shows clearly labeled demo results from a small MovieLens catalogue. The server ranks fixture films by shared genres. Hybrid and collaborative requests explicitly fall back to content-based results; ratings exclude films but do not simulate a trained preference model. Illustrations under `frontend/public/artwork/` are original SVG placeholders, not movie posters or stills. Fonts are bundled locally.

The Python service lives in [`backend/`](backend/README.md). To connect it, copy `frontend/.env.example` to `frontend/.env.local` and set `RECOMMENDATION_API_URL` (and optionally `RECOMMENDATION_API_TOKEN`). Restart Next.js. The configured app starts with an empty selection and forwards requests to:

- `GET {RECOMMENDATION_API_URL}/movies?q=title&limit=10`: `{ items: Movie[], fuzzy }` (`fuzzy`: only guesses at a misspelled title)
- `GET {RECOMMENDATION_API_URL}/services?country=US`: streaming services with listings there
- `GET/DELETE /me`, `POST /me/ratings`, `PUT/DELETE /me/ratings/{id}` and `/me/watchlist/{id}`: what one visitor saved, with their cookie's random ID in `X-Visitor`
- `POST {RECOMMENDATION_API_URL}/recommendations`: request and response schemas in `frontend/src/lib/types.ts`.

Requests include `seedMovieIds` (1 to 3), optional `filters`, `method`, `limit`, integer 1–5 `ratings`, and `excludeRated`. Responses include `seedMovies`, `requestedMethod`, `appliedMethod`, `fallbackReason`, `isDemo`, and ordered `items`, each with a movie, rank, and supported reasons. Methods are `hybrid`, `content_based`, and `collaborative`. The service owns ranking and cold-start decisions; method fallbacks must include a reason. Credentials remain server-side. Service errors surface in the UI and never silently switch to demo data.

Ratings and the watchlist are saved by the service under a random ID in an httpOnly cookie, made on the first save. Ratings kept in the browser by older versions are copied over once. In demo mode everything stays in browser storage. Changing inputs does not replace displayed results until submission; Retry resends the failed request.

## Verification

Run from `frontend/`:

```sh
bun run lint
bun run typecheck
bun run test
bun run build
bun run test:e2e
```

Browser tests use installed Microsoft Edge through Playwright and start two production servers: port 3100 in demo mode, and 3101 in connected mode with test answers. They never reach the real backend. Run `bun run build` first. Change `channel` in `frontend/playwright.config.ts` if using another installed browser. Tests cover responsive widths, keyboard search, filters, the watchlist, saving and undoing, ratings, loading, retries, empty results, failed artwork, and search errors.

This checkout already had Husky and lint-staged tooling. Its pre-commit hook becomes active once the folder is a Git repository. `bun.lock` is maintained; no Git commit or deployment is created by this setup.
