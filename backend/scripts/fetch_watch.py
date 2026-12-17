"""Save which streaming services have each film, for the "only films I can watch" filter.

Uses the same TMDB_API_KEY as fetch_images.py (the listings come from JustWatch).
Takes about 10 minutes for 17,000 films. Listings change all the time, so run it
again every week or two: it rebuilds dataset/model/watch.npz from scratch, and
keeps the old file if it is stopped or TMDB is down.

Only services that include the film are saved (subscription, free, or with ads),
not the ones that rent or sell it.
"""

import csv
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
from dotenv import load_dotenv

from fetch_images import BACKEND_DIR, DATA_DIR, check_key, get_json

OUTPUT = DATA_DIR / "watch.npz"
WORKERS = 12
KINDS = ("flatrate", "free", "ads")
PLAN = re.compile(r"\s+(standard |basic |essential )?with ads$", re.IGNORECASE)


def main() -> None:
    load_dotenv(BACKEND_DIR / ".env")
    key = os.getenv("TMDB_API_KEY", "").strip()
    if not key:
        sys.exit("Set TMDB_API_KEY in backend/.env first.")
    check_key(key)
    with (DATA_DIR / "links.csv").open(encoding="utf-8") as file:
        links = [(r["movieId"], str(int(float(r["tmdbId"])))) for r in csv.DictReader(file) if r["tmdbId"]]
    print(f"Checking {len(links)} films ...", flush=True)

    films, countries, services, logos = [], {}, {}, {}
    rows: list[tuple[int, int, int]] = []
    failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        bodies = pool.map(lambda link: get_json(f"movie/{link[1]}/watch/providers", key), links)
        for count, ((movie_id, _), body) in enumerate(zip(links, bodies), start=1):
            failed += body is None
            film = len(films)
            films.append(movie_id)
            for country, listing in ((body or {}).get("results") or {}).items():
                names = set()
                for provider in (p for kind in KINDS for p in listing.get(kind) or []):
                    # "Netflix Standard with Ads" is still Netflix to a viewer.
                    name = PLAN.sub("", provider["provider_name"]).strip()
                    names.add(name)
                    if name == provider["provider_name"] or name not in logos:
                        logos[name] = provider.get("logo_path") or ""
                place = countries.setdefault(country, len(countries))
                rows += [(film, place, services.setdefault(name, len(services))) for name in names]
            if count % 2000 == 0:
                print(f"  {count}/{len(links)}", flush=True)
    if failed > len(links) * 0.02:
        sys.exit(f"{failed} lookups failed, so the old file was kept. Please run this again later.")

    film, country, service = np.array(rows, np.int32).T
    partial = OUTPUT.with_name("watch.part.npz")
    np.savez_compressed(
        partial,
        films=np.array(films), film=film, country=country.astype(np.int16),
        service=service.astype(np.int16), countries=np.array(list(countries)),
        services=np.array(list(services)), logos=np.array([logos[name] for name in services]),
        checked=np.array(date.today().isoformat()),
    )
    partial.replace(OUTPUT)
    print(f"Done: {OUTPUT} ({len(rows):,} listings, {len(countries)} countries, {failed} failed)")


if __name__ == "__main__":
    main()
