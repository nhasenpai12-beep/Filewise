"""Talk to TMDB (themoviedb.org): film details, actors, and where to watch."""

import json
import logging
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

import certifi

API = "https://api.themoviedb.org/3"
CONTEXT = ssl.create_default_context(cafile=certifi.where())
TIMEOUT = 8  # seconds: someone is waiting with the popup open
CACHE_SECONDS = 24 * 60 * 60
CACHE_FILMS = 500
# English trailers come first; the others cover films that only have one in their
# own language. "null" means a video with no language set.
TRAILER_LANGUAGES = "en,null,fr,es,de,it,ja,ko,zh,cn,hi,ru,pt,sv,da"
log = logging.getLogger("uvicorn.error")


def tmdb_request(path: str, key: str) -> urllib.request.Request:
    headers = {"Accept": "application/json"}
    url = f"{API}/{path}"
    if key.startswith("eyJ"):  # read access tokens are JWTs, which start like this
        headers["Authorization"] = f"Bearer {key}"
    else:
        url += f"{'&' if '?' in url else '?'}api_key={key}"
    return urllib.request.Request(url, headers=headers)


class TmdbClient:
    def __init__(self, key: str):
        self.key = key.strip()
        self._cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._lock = threading.Lock()

    def movie(self, tmdb_id: str) -> dict | None:
        """Details, credits, videos and watch providers, or None when TMDB can't help right now."""
        if not self.key:
            return None
        with self._lock:
            saved = self._cache.get(tmdb_id)
            if saved and saved[0] > time.monotonic():
                return saved[1]
        try:
            body = self._fetch(
                f"movie/{tmdb_id}?append_to_response=credits,videos,watch/providers"
                f"&include_video_language={TRAILER_LANGUAGES}"
            )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            # Log the kind of error only: the address can contain the API key.
            log.warning("TMDB lookup failed for film %s: %s", tmdb_id, type(error).__name__)
            return None
        with self._lock:
            self._cache.pop(tmdb_id, None)
            self._cache[tmdb_id] = (time.monotonic() + CACHE_SECONDS, body)
            while len(self._cache) > CACHE_FILMS:
                self._cache.popitem(last=False)
        return body

    def _fetch(self, path: str) -> dict:
        with urllib.request.urlopen(
            tmdb_request(path, self.key), timeout=TIMEOUT, context=CONTEXT
        ) as response:
            return json.load(response)
