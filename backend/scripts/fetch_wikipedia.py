"""Collect each film's plot, themes and series from Wikipedia and Wikidata.

    .venv\\Scripts\\python scripts\\fetch_wikipedia.py

build_profiles.py uses the plots to tell what films outside MovieLens' tag
genome are like, and the app uses the series to avoid listing every sequel.
Both sources allow this: Wikidata is public domain, Wikipedia text is CC BY-SA 4.0.
Safe to stop with Ctrl+C and run again: finished films are skipped.
"""

import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from http.client import HTTPException
from pathlib import Path

import certifi
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data import WIKI_FILE  # noqa: E402

MODEL = Path(__file__).resolve().parents[2] / "dataset" / "model"
CONTEXT = ssl.create_default_context(cafile=certifi.where())
HEADERS = {"User-Agent": "film-recommender-data-script/1.0", "Accept": "application/json"}
FACTS = {"P136": "genres", "P921": "subjects", "P840": "places", "P57": "directors"}
LINKS = {"P179": "series", "P155": "after", "P156": "before"}
FILMS_PER_QUERY, ARTICLES_PER_QUERY = 150, 50
MAX_TEXT = 8000
PAUSE = 0.5  # seconds between requests, to be a polite guest


def ask(url: str, fields: dict) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, data=body, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=90, context=CONTEXT) as response:
                answer = json.load(response)
            time.sleep(PAUSE)
            return answer
        except (OSError, HTTPException, json.JSONDecodeError) as error:
            headers = getattr(error, "headers", None) or {}
            wait = headers.get("Retry-After") or ""
            time.sleep(float(wait) if wait.isdigit() else 5 * 2**attempt)
    raise SystemExit(f"{url} keeps failing. Run this again later to continue.")


def facts_for(films: list[str]) -> dict[str, dict]:
    """What Wikidata knows about the films with these IMDb ids."""
    wanted = " ".join(f"wdt:{code}" for code in [*FACTS, *LINKS])
    query = f"""SELECT ?imdb ?p ?value ?label ?other ?article WHERE {{
      VALUES ?imdb {{ {" ".join(f'"{film}"' for film in films)} }}
      ?film wdt:P345 ?imdb .
      {{ VALUES ?p {{ {wanted} }} ?film ?p ?value .
         OPTIONAL {{ ?value rdfs:label ?label FILTER(LANG(?label) = "en") }}
         OPTIONAL {{ ?value wdt:P345 ?other }} }}
      UNION {{ ?article schema:about ?film ; schema:isPartOf <https://en.wikipedia.org/> }}
    }}"""
    rows = ask("https://query.wikidata.org/sparql", {"query": query, "format": "json"})
    found: dict[str, dict] = defaultdict(lambda: defaultdict(set))
    for row in rows["results"]["bindings"]:
        film = found[row["imdb"]["value"]]
        if "article" in row:
            title = row["article"]["value"].split("/wiki/", 1)[1]
            film["article"].add(urllib.parse.unquote(title).replace("_", " "))
            continue
        code = row["p"]["value"].rsplit("/", 1)[1]
        if code in FACTS:
            film[FACTS[code]].add(row.get("label", {}).get("value", "").lower())
        elif code == "P179":
            film["series"].add(row.get("label", row["value"])["value"])
        elif "other" in row:  # the film before or after this one
            film[LINKS[code]].add(row["other"]["value"])
    return {film: {k: sorted(v - {""}) for k, v in facts.items()} for film, facts in found.items()}


def drop_nested(text: str, start: str, end: str) -> str:
    """Remove {{templates}} and {|tables|}, which can contain each other."""
    kept, depth, at = [], 0, 0
    for mark in re.finditer(f"{re.escape(start)}|{re.escape(end)}", text):
        if depth == 0:
            kept.append(text[at : mark.start()])
        depth = max(0, depth + (1 if mark[0] == start else -1))
        at = mark.end()
    return "".join(kept) + (text[at:] if depth == 0 else "")


def readable(wikitext: str) -> str:
    """The introduction and the plot, as plain words."""
    text = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref.*?</ref>", "", wikitext, flags=re.DOTALL)
    text = drop_nested(drop_nested(text, "{{", "}}"), "{|", "|}")
    parts = re.split(r"^==([^=].*?)==\s*$", text, flags=re.MULTILINE)
    wanted = [parts[0]] + [
        body for name, body in zip(parts[1::2], parts[2::2])
        if re.search(r"plot|synopsis|premise|story|summary|content|overview|theme", name, re.I)
    ]
    text = " ".join(wanted)
    text = re.sub(r"\[\[(?:File|Image|Category):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+ ?([^\]]*)\]", r"\1", text)
    text = re.sub(r"<[^>]+>|'{2,}|=+|&nbsp;|__\w+__", " ", text)
    return " ".join(text.split())[:MAX_TEXT]


def articles(titles: list[str]) -> dict[str, str]:
    answer = ask("https://en.wikipedia.org/w/api.php", {
        "action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
        "redirects": 1, "format": "json", "formatversion": 2, "maxlag": 5, "titles": "|".join(titles),
    })
    if "error" in answer:  # their servers are busy
        time.sleep(10)
        return articles(titles)
    query = answer["query"]
    texts = {
        page["title"]: readable(page["revisions"][0]["slots"]["main"]["content"])
        for page in query.get("pages", []) if page.get("revisions")
    }
    moved = {m["from"]: m["to"] for kind in ("normalized", "redirects") for m in query.get(kind, [])}
    result = {}
    for title in titles:
        place = moved.get(title, title)
        result[title] = texts.get(moved.get(place, place), "")
    return result


def main() -> None:
    links = pd.read_csv(MODEL / "links.csv", dtype=str, keep_default_na=False)
    films = {f"tt{imdb.zfill(7)}": film for film, imdb in zip(links["movieId"], links["imdbId"])}
    path = MODEL / WIKI_FILE
    done = set()
    if path.exists():
        with path.open(encoding="utf-8") as file:
            done = {json.loads(line)["movieId"] for line in file if line.endswith("\n")}
    todo = [imdb for imdb, film in films.items() if film not in done]
    print(f"{len(todo):,} films to look up", flush=True)
    with path.open("a", encoding="utf-8") as file:
        for a in range(0, len(todo), FILMS_PER_QUERY):
            batch = todo[a : a + FILMS_PER_QUERY]
            facts = facts_for(batch)
            titles = {imdb: fact.pop("article")[0] for imdb, fact in facts.items() if fact.get("article")}
            names, texts = sorted(set(titles.values())), {}
            for b in range(0, len(names), ARTICLES_PER_QUERY):
                texts |= articles(names[b : b + ARTICLES_PER_QUERY])
            for imdb in batch:
                row = {"movieId": films[imdb], "imdbId": imdb, **facts.get(imdb, {}),
                       "text": texts.get(titles.get(imdb, ""), "")}
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
            print(f"  {min(a + FILMS_PER_QUERY, len(todo)):,} of {len(todo):,}", flush=True)
    print(f"Done: {path}")


if __name__ == "__main__":
    main()
