"""What visitors save: their ratings, watchlist and hidden films, in a small SQLite database.

There are no accounts. The frontend gives each browser a long random id in a
cookie and sends it here; only a hash of it is stored, with no name, email or
IP address. Someone who copies the database can't use it to act as a visitor.
"""

import hashlib
import sqlite3
import threading
import time
from pathlib import Path

MAX_SAVED = 500  # per visitor and list
LISTS = ("watchlist", "hidden")  # films without stars
KEEP_SECONDS = 365 * 24 * 60 * 60  # forget visitors who haven't been back for a year
SCHEMA = """
CREATE TABLE IF NOT EXISTS visitors (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    last_seen INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ratings (
    visitor INTEGER NOT NULL REFERENCES visitors(id) ON DELETE CASCADE,
    movie_id TEXT NOT NULL,
    stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    saved_at INTEGER NOT NULL,
    PRIMARY KEY (visitor, movie_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS watchlist (
    visitor INTEGER NOT NULL REFERENCES visitors(id) ON DELETE CASCADE,
    movie_id TEXT NOT NULL,
    saved_at INTEGER NOT NULL,
    PRIMARY KEY (visitor, movie_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hidden (
    visitor INTEGER NOT NULL REFERENCES visitors(id) ON DELETE CASCADE,
    movie_id TEXT NOT NULL,
    saved_at INTEGER NOT NULL,
    PRIMARY KEY (visitor, movie_id)
) WITHOUT ROWID;
"""


class ListFull(Exception):
    pass


class VisitorStore:
    def __init__(self, path: Path | str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # One connection shared by the server's threads, one at a time.
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.executescript(SCHEMA)
            self._db.execute(
                "DELETE FROM visitors WHERE last_seen < ?", (int(time.time()) - KEEP_SECONDS,)
            )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _find(self, token: str) -> int | None:
        row = self._db.execute(
            "SELECT id FROM visitors WHERE token_hash = ?", (self._hash(token),)
        ).fetchone()
        return row[0] if row else None

    def _find_or_add(self, token: str) -> int:
        self._db.execute(
            "INSERT INTO visitors (token_hash, last_seen) VALUES (?, ?)"
            " ON CONFLICT (token_hash) DO UPDATE SET last_seen = excluded.last_seen",
            (self._hash(token), int(time.time())),
        )
        return self._find(token)

    def saved(self, token: str) -> tuple[dict[str, int], list[str], list[str]]:
        """Ratings (oldest first), then the watchlist and hidden films (newest first)."""
        with self._lock, self._db:
            visitor = self._find(token)
            if visitor is None:
                return {}, [], []
            self._db.execute(
                "UPDATE visitors SET last_seen = ? WHERE id = ?", (int(time.time()), visitor)
            )
            ratings = self._db.execute(
                "SELECT movie_id, stars FROM ratings WHERE visitor = ? ORDER BY saved_at, movie_id",
                (visitor,),
            ).fetchall()
            watchlist, hidden = (
                [
                    movie_id
                    for (movie_id,) in self._db.execute(
                        f"SELECT movie_id FROM {name} WHERE visitor = ?"
                        " ORDER BY saved_at DESC, movie_id",
                        (visitor,),
                    )
                ]
                for name in LISTS
            )
        return dict(ratings), watchlist, hidden

    def rate(self, token: str, ratings: dict[str, int], replace: bool = True) -> None:
        """Save ratings. With replace=False, ones already saved are left as they are."""
        conflict = (
            "DO UPDATE SET stars = excluded.stars, saved_at = excluded.saved_at"
            if replace
            else "DO NOTHING"
        )
        with self._lock, self._db:  # all of them are saved, or none
            visitor = self._find_or_add(token)
            self._db.executemany(
                "INSERT INTO ratings VALUES (?, ?, ?, ?)"
                f" ON CONFLICT (visitor, movie_id) {conflict}",
                [(visitor, movie, stars, time.time_ns()) for movie, stars in ratings.items()],
            )
            self._check_room("ratings", visitor)

    def add(self, token: str, name: str, movie_id: str) -> None:
        """Put a film on the watchlist or among the hidden ones."""
        assert name in LISTS
        with self._lock, self._db:
            visitor = self._find_or_add(token)
            self._db.execute(
                f"INSERT INTO {name} VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                (visitor, movie_id, time.time_ns()),
            )
            self._check_room(name, visitor)

    def _check_room(self, table: str, visitor: int) -> None:
        count = self._db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE visitor = ?", (visitor,)
        ).fetchone()[0]
        if count > MAX_SAVED:
            raise ListFull  # undoes the insert

    def remove(self, token: str, table: str, movie_id: str) -> None:
        assert table in ("ratings", *LISTS)
        with self._lock, self._db:
            visitor = self._find(token)
            if visitor is not None:
                self._db.execute(
                    f"DELETE FROM {table} WHERE visitor = ? AND movie_id = ?", (visitor, movie_id)
                )

    def forget(self, token: str) -> None:
        """Delete everything about this visitor."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM visitors WHERE token_hash = ?", (self._hash(token),))
