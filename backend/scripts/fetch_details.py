"""Fetch plot overviews, credits and keywords from TMDB for the chat's knowledge base.

Uses the same TMDB_API_KEY as fetch_images.py. Writes one JSON object per line
to dataset/model/tmdb_details.jsonl. Safe to stop with Ctrl+C and run
again: finished movies are skipped.
"""

import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from dotenv import load_dotenv

from fetch_images import BACKEND_DIR, DATA_DIR, check_key, get_json

OUTPUT = DATA_DIR / "tmdb_details.jsonl"
WORKERS = 6


def summarize(movie_id: str, body: dict) -> dict:
    crew = body.get("credits", {}).get("crew", [])
    cast = body.get("credits", {}).get("cast", [])
    keywords = body.get("keywords", {}).get("keywords", [])
    return {
        "movieId": movie_id,
        "overview": body.get("overview") or "",
        "tagline": body.get("tagline") or "",
        "runtime": body.get("runtime") or None,
        "directors": [p["name"] for p in crew if p.get("job") == "Director"][:2],
        "cast": [p["name"] for p in sorted(cast, key=lambda p: p.get("order", 99))][:4],
        "keywords": [k["name"] for k in keywords][:12],
    }


def lookup(movie_id: str, tmdb_id: str, key: str) -> dict | None:
    body = get_json(f"movie/{tmdb_id}?append_to_response=credits,keywords", key)
    if body is None:
        return None
    return summarize(movie_id, body) if body else {"movieId": movie_id}


def main() -> None:
    load_dotenv(BACKEND_DIR / ".env")
    key = os.getenv("TMDB_API_KEY", "").strip()
    if not key:
        sys.exit("Set TMDB_API_KEY in backend/.env first.")

    with (DATA_DIR / "links.csv").open(encoding="utf-8") as file:
        links = [
            (row["movieId"], str(int(float(row["tmdbId"]))))
            for row in csv.DictReader(file)
            if row["tmdbId"].strip()
        ]
    done = set()
    if OUTPUT.exists():
        with OUTPUT.open(encoding="utf-8") as file:
            done = {json.loads(line)["movieId"] for line in file if line.strip()}
    todo = [(m, t) for m, t in links if m not in done]
    print(f"{len(done)} already done, {len(todo)} to look up")
    if not todo:
        return
    check_key(key)

    pool = ThreadPoolExecutor(WORKERS)
    with OUTPUT.open("a", encoding="utf-8") as file:
        futures = [pool.submit(lookup, m, t, key) for m, t in todo]
        try:
            for count, future in enumerate(as_completed(futures), start=1):
                row = future.result()
                if row:
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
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
