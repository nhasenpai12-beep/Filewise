# Framewise

[![Backend tests](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/backend.yml/badge.svg?branch=develop)](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/backend.yml)
[![Frontend tests](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/frontend.yml/badge.svg?branch=develop)](https://github.com/nhasenpai12-beep/Filewise/actions/workflows/frontend.yml)

**Pick a film you love. Get films that feel like it, not just the famous ones, and see why each was chosen.**

![Framewise showing The Martian as the first pick for someone who chose Interstellar](docs/screenshot.png)

*Demo mode, with its own placeholder artwork. The full app shows real posters.*

## What you can do

- Start from one film, or combine up to three
- See why each film was picked: shared genres, moods and themes
- Filter by genre, years, length, and the streaming services in your country
- Open a film for its cast, trailer and where to watch it
- Rate films, save them for later, or mark them "Not interested", with no account
- Ask for a film in your own words in the chat

## How it picks films

It knows about 17,000 films and combines two questions:

1. **What did fans of this film also love?** Two models, EASE and KNN, learn this from 32 million MovieLens ratings by 200,000 people.
2. **What does this film feel like?** Each film has a profile of its mood, themes and style. Newer films have few viewer tags, so their profiles are estimated from their genres, their Wikipedia article and the films liked by the same people.

The more films you rate, the more your own taste shapes the list.

### The *Forrest Gump* problem

Earlier versions kept recommending *Forrest Gump*, whatever film you chose. Nearly everyone likes it, so it scores well in tests and helps nobody. Now likeness comes first, and films that everyone likes are held back. In a check on 600 well-known films, *Forrest Gump* went from 10.2% of the lists to 2.5%.

### How good is it?

Tested on 3,000 people whose ratings the models had never seen, using their hidden favourites:

| Films rated | Picks, out of 10, that were among their favourites |
|---|---|
| 0 | 2.2 |
| 5 | 3.6 |
| 20 | 4.7 |

Fixing the *Forrest Gump* problem lowered these scores: with no ratings, it was 3.5 before. I kept the change because the lists fit the chosen film better. The real numbers are probably higher, since a good film the person never rated counts as a miss.

The [backend README](https://github.com/nhasenpai12-beep/Filewise/blob/develop/backend/README.md) has the full method, the tests, and what didn't work.

**Built with** Next.js, TypeScript and Tailwind CSS, and Python with FastAPI, NumPy, SciPy and scikit-learn.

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

Also needs Python (tested with 3.15). The film data may not be redistributed, so you download it and train the model once (see [The dataset](#the-dataset)). That takes about 10 minutes after a 240 MB download.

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

This gives films up to 2023, without posters. Newer films, better matching, posters, trailers, streaming services and the AI chat are extra steps, and some need a free or paid API key. They are in the [backend README](https://github.com/nhasenpai12-beep/Filewise/blob/develop/backend/README.md).

## Branches

| Branch | What it holds |
|---|---|
| `main` | This page and the setup files |
| [`develop`](https://github.com/nhasenpai12-beep/Filewise/tree/develop) | The whole app. **Use this one to run it** |
| [`frontend/movie-ui`](https://github.com/nhasenpai12-beep/Filewise/tree/frontend/movie-ui) | Frontend work, one feature per commit |
| [`backend/recommender`](https://github.com/nhasenpai12-beep/Filewise/tree/backend/recommender) | Backend work, one feature per commit |

GitHub runs the tests on every push: 82 for the backend, and 22 unit and 26 browser tests for the frontend.

## The dataset

The data is not in this repo: the licences don't allow sharing copies, and it is large: about 1.1 GB to download, 2.4 GB once the model is built. `backend/scripts/download_data.py` downloads each part into a `dataset/` folder next to `backend/`.

| Dataset | Where it comes from | What it is | What we use it for |
|---|---|---|---|
| [MovieLens 32M](https://grouplens.org/datasets/movielens/32m/) | GroupLens Research, University of Minnesota | 32 million star ratings (0.5 to 5) and 2 million tags given by 200,948 people on the MovieLens website between 1995 and 2023, for 87,585 films, with genres and links to IMDb and TMDB | Training and testing the models |
| [MovieLens tag genome](https://grouplens.org/datasets/movielens/25m/) (from MovieLens 25M) | GroupLens Research | A score from 0 to 1 for how well each of 1,128 tags, such as "twist ending" or "time travel", fits each of about 13,800 films | Each film's mood, theme and style profile |
| [Letterboxd ratings 2025](https://huggingface.co/datasets/titouann/letterboxd-10m-movies-ratings-2025) | Public Letterboxd ratings, collected and shared on Hugging Face by a third party | 10.5 million ratings from about 6,500 Letterboxd users, including films up to 2025 | Adding 4,651 newer films that MovieLens doesn't have |
| [IMDb datasets](https://developer.imdb.com/non-commercial-datasets/) | IMDb | Name, year, genres, length and average rating of every title | Matching Letterboxd films to real titles |
| Wikipedia and Wikidata | Wikimedia, fetched by script | Plot summaries and facts | Estimating profiles for films without tag scores (the text is never shown) |
| TMDB and JustWatch | Fetched while the site runs | Posters, cast, trailers and where to watch | Shown on the site only, never used for training |

| Command | Downloads | Size |
|---|---|---|
| `download_data.py` | MovieLens 32M | 240 MB |
| `download_data.py ml-25m` | the tag genome | 250 MB |
| `download_data.py letterboxd` | Letterboxd ratings and IMDb lists | 590 MB |

The first one is enough to run the app. The other two add newer films and better matching.

### Licences

MovieLens, Letterboxd and IMDb data are for non-commercial use, so this project is too. Wikidata is public domain and Wikipedia text is CC BY-SA 4.0. This product uses the TMDB API but is not endorsed or certified by TMDB.
