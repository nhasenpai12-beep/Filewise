"""Download a MovieLens dataset into dataset/ (default: ml-32m, about 240 MB).

    .venv\\Scripts\\python scripts\\download_data.py
    .venv\\Scripts\\python scripts\\download_data.py ml-25m         what films are like, about 250 MB
    .venv\\Scripts\\python scripts\\download_data.py ml-latest-small
    .venv\\Scripts\\python scripts\\download_data.py letterboxd     newer films, about 590 MB

"letterboxd" also fetches IMDb's film lists, which add_recent_films.py needs. Both
are for personal, non-commercial use.
"""

import argparse
import hashlib
import shutil
import ssl
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import certifi

BASE = "https://files.grouplens.org/datasets/movielens"
DATASETS = ["ml-32m", "ml-25m", "ml-latest-small"]
RATINGS = {"movies.csv", "ratings.csv", "tags.csv", "links.csv"}
WANTED = {"ml-25m": {"genome-scores.csv", "genome-tags.csv"}}  # the rest is in ml-32m
RECENT = {
    "letterboxd/ratings.csv": "https://huggingface.co/datasets/titouann/"
    "letterboxd-10m-movies-ratings-2025/resolve/main/train.csv",
    "imdb/title.basics.tsv.gz": "https://datasets.imdbws.com/title.basics.tsv.gz",
    "imdb/title.ratings.tsv.gz": "https://datasets.imdbws.com/title.ratings.tsv.gz",
}
DATASET_DIR = Path(__file__).resolve().parents[2] / "dataset"


def download_recent(context: ssl.SSLContext) -> None:
    for name, url in RECENT.items():
        target = DATASET_DIR / name
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {name} ...", flush=True)
        partial = target.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60, context=context) as response:
            with partial.open("wb") as file:
                shutil.copyfileobj(response, file, 1 << 20)
        partial.replace(target)  # a stopped download never looks finished


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("name", nargs="?", default=DATASETS[0], choices=[*DATASETS, "letterboxd"])
    name = parser.parse_args().name
    context = ssl.create_default_context(cafile=certifi.where())
    if name == "letterboxd":
        return download_recent(context)
    target = DATASET_DIR / name
    target.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryFile() as file:
        print(f"Downloading {BASE}/{name}.zip ...", flush=True)
        digest = hashlib.md5()
        with urllib.request.urlopen(f"{BASE}/{name}.zip", timeout=60, context=context) as response:
            while block := response.read(1 << 20):
                file.write(block)
                digest.update(block)
        if name != "ml-latest-small":  # GroupLens publishes a checksum for the fixed releases only
            with urllib.request.urlopen(f"{BASE}/{name}.zip.md5", timeout=60, context=context) as r:
                expected = r.read().decode().split()[0]
            if digest.hexdigest() != expected:
                raise SystemExit("The download is damaged (checksum mismatch). Please run this again.")
            print("  checksum ok")
        with zipfile.ZipFile(file) as archive:
            for member in archive.namelist():
                filename = Path(member).name
                if filename in WANTED.get(name, RATINGS):
                    with archive.open(member) as source, (target / filename).open("wb") as out:
                        shutil.copyfileobj(source, out)
                    print(f"  saved {filename}", flush=True)
    print(f"Done: {target}")


if __name__ == "__main__":
    main()
