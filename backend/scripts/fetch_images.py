"""Look up TMDB poster and backdrop images for every MovieLens movie.

Needs TMDB_API_KEY in backend/.env: either the "API Key" or the "API Read
Access Token" from https://www.themoviedb.org/settings/api (free account).
Safe to stop with Ctrl+C and run again: finished movies are skipped.
"""

import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.tmdb import CONTEXT, tmdb_request  # noqa: E402

DATA_DIR = BACKEND_DIR.parent / "dataset" / "model"
OUTPUT = DATA_DIR / "tmdb_images.csv"
WORKERS = 6


def check_key(key: str) -> None:
    try:
        urllib.request.urlopen(tmdb_request("configuration", key), timeout=20, context=CONTEXT)
    except urllib.error.HTTPError as error:
        if error.code == 401:
            sys.exit("TMDB rejected the key. Check TMDB_API_KEY in backend/.env.")
        raise


def get_json(path: str, key: str) -> dict | None:
    """The reply, {} when TMDB doesn't know the film, or None to try again another time."""
    for attempt in range(5):
        try:
            with urllib.request.urlopen(
                tmdb_request(path, key), timeout=20, context=CONTEXT
            ) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return {}
            if error.code != 429 and error.code < 500:
                return None
            time.sleep(float(error.headers.get("Retry-After") or 2**attempt))
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(2**attempt)
    return None


def fill_tmdb_ids(key: str) -> None:
    """Films added from Letterboxd only have an IMDb id: look up their TMDB id once."""
    path = DATA_DIR / "links.csv"
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    missing = [row for row in rows if row["movieId"].startswith("tt") and not row["tmdbId"]]
    if not missing:
        return
    print(f"Looking up {len(missing)} TMDB ids ...", flush=True)

    def find(row: dict) -> None:
        body = get_json(f"find/{row['movieId']}?external_source=imdb_id", key)
        films = (body or {}).get("movie_results") or []
        if films:
            row["tmdbId"] = str(films[0]["id"])

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(find, missing))
    partial = path.with_suffix(".part")
    with partial.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, ["movieId", "imdbId", "tmdbId"])
        writer.writeheader()
        writer.writerows(rows)
    partial.replace(path)


def lookup(movie_id: str, tmdb_id: str, key: str) -> list[str] | None:
    body = get_json(f"movie/{tmdb_id}", key)
    if body is None:
        return None
    return [movie_id, body.get("poster_path") or "", body.get("backdrop_path") or ""]


def main() -> None:
    load_dotenv(BACKEND_DIR / ".env")
    key = os.getenv("TMDB_API_KEY", "").strip()
    if not key:
        sys.exit("Set TMDB_API_KEY in backend/.env first.")
    fill_tmdb_ids(key)

    with (DATA_DIR / "links.csv").open(encoding="utf-8") as file:
        links = [
            (row["movieId"], str(int(float(row["tmdbId"]))))
            for row in csv.DictReader(file)
            if row["tmdbId"].strip()
        ]
    done = set()
    if OUTPUT.exists():
        with OUTPUT.open(encoding="utf-8") as file:
            done = {row["movieId"] for row in csv.DictReader(file)}
    todo = [(movie_id, tmdb_id) for movie_id, tmdb_id in links if movie_id not in done]
    print(f"{len(done)} already done, {len(todo)} to look up")
    if not todo:
        return
    check_key(key)

    new_file = not OUTPUT.exists()
    pool = ThreadPoolExecutor(WORKERS)
    with OUTPUT.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if new_file:
            writer.writerow(["movieId", "posterPath", "backdropPath"])
        futures = [pool.submit(lookup, m, t, key) for m, t in todo]
        try:
            for count, future in enumerate(as_completed(futures), start=1):
                row = future.result()
                if row:
                    writer.writerow(row)
                if count % 250 == 0:
                    file.flush()
                    print(f"  {count}/{len(todo)}")
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            print("Stopped. Run again to continue where you left off.")
            return
    pool.shutdown()
    print(f"Done: {OUTPUT}")


if __name__ == "__main__":
    main()
