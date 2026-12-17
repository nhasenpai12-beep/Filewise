"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import {
  movieSchema,
  ratingSchema,
  savedSchema,
  type Movie,
  type Saved,
} from "./types";

export type SavedRating = Saved["ratings"][number];

const RATINGS_KEY = "framewise:ratings:v1";
const WATCHLIST_KEY = "framewise:watchlist:v1";
const HIDDEN_KEY = "framewise:hidden:v1";
const NOTHING: Saved = { ratings: [], watchlist: [], hidden: [] };
const MAX_SAVED = 500;
// Older visits kept only a title and year with each rating.
const localRatingsSchema = z
  .array(
    ratingSchema.extend({
      title: z.string().min(1),
      year: z.number().int().optional(),
    }),
  )
  .max(MAX_SAVED);

function readLocal(): Saved {
  const read = <T>(key: string, schema: z.ZodType<T[]>): T[] => {
    try {
      return schema.parse(JSON.parse(localStorage.getItem(key) ?? "[]"));
    } catch {
      return []; // missing, damaged or blocked storage
    }
  };
  const ratings = read(RATINGS_KEY, localRatingsSchema).map(
    ({ movieId, rating, title, year }) => ({
      movie: { id: movieId, title, year, genres: [] },
      rating,
    }),
  );
  return {
    ratings: [
      ...new Map(ratings.map((item) => [item.movie.id, item])).values(),
    ],
    watchlist: read(WATCHLIST_KEY, z.array(movieSchema).max(MAX_SAVED)),
    hidden: read(HIDDEN_KEY, z.array(movieSchema).max(MAX_SAVED)),
  };
}

function writeLocal({ ratings, watchlist, hidden }: Saved) {
  try {
    const flat = ratings.map(({ movie, rating }) => ({
      movieId: movie.id,
      title: movie.title,
      year: movie.year,
      rating,
    }));
    localStorage.setItem(RATINGS_KEY, JSON.stringify(flat));
    localStorage.setItem(WATCHLIST_KEY, JSON.stringify(watchlist));
    localStorage.setItem(HIDDEN_KEY, JSON.stringify(hidden));
  } catch {
    /* Session state still works. */
  }
}

async function call(path: string, method: string, body?: unknown) {
  const response = await fetch(`/api/me${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok)
    throw new Error(
      response.status === 409
        ? "Your list is full. Remove a film to add another."
        : "That couldn’t be saved, so it was undone. Please try again.",
    );
  return response;
}

/** Ratings with one film's entry replaced, added at the end, or removed. */
function put(list: SavedRating[], id: string, item?: SavedRating) {
  if (!item) return list.filter((other) => other.movie.id !== id);
  return list.some((other) => other.movie.id === id)
    ? list.map((other) => (other.movie.id === id ? item : other))
    : [...list, item];
}

/**
 * The visitor's ratings, watchlist and hidden films. With the service connected they live in
 * its database; in the demo they stay in this browser.
 */
export function useSaved(isDemo: boolean) {
  const [saved, setSaved] = useState(NOTHING);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const current = useRef(saved); // what the page shows
  const confirmed = useRef(saved); // what the database is known to hold
  const queue = useRef(Promise.resolve()); // one save at a time, in order
  const latest = useRef(new Map<string, number>());

  const show = useCallback((next: Saved) => {
    current.current = next;
    setSaved(next);
  }, []);

  useEffect(() => {
    let stopped = false;
    async function load() {
      const local = readLocal();
      let found = local;
      if (!isDemo) {
        try {
          const bring = local.ratings.map(({ movie, rating }) => ({
            movieId: movie.id,
            rating,
          }));
          const response = bring.length
            ? await call("/ratings", "POST", { ratings: bring })
            : await call("", "GET");
          found = savedSchema.parse(await response.json());
          if (bring.length) localStorage.removeItem(RATINGS_KEY);
        } catch {
          if (!stopped)
            setProblem(
              "We couldn’t load your saved films. Reload the page to try again.",
            );
        }
      }
      if (stopped) return;
      confirmed.current = found;
      show(found);
      setReady(true);
    }
    void load();
    return () => {
      stopped = true;
    };
  }, [isDemo, show]);

  /** Show a change right away, save it, and undo it if saving fails. */
  function change(
    key: string,
    apply: (from: Saved, source?: Saved) => Saved,
    send: () => Promise<unknown>,
  ) {
    setProblem(null);
    show(apply(current.current));
    if (isDemo) {
      writeLocal(current.current);
      return;
    }
    const version = (latest.current.get(key) ?? 0) + 1;
    latest.current.set(key, version);
    queue.current = queue.current.then(async () => {
      try {
        await send();
        confirmed.current = apply(confirmed.current);
      } catch (error) {
        setProblem(
          error instanceof Error && !(error instanceof TypeError)
            ? error.message
            : "That couldn’t be saved, so it was undone. Please try again.",
        );
        if (latest.current.get(key) === version)
          show(apply(current.current, confirmed.current));
      }
    });
  }

  function setRating(movie: Movie, rating: number | null) {
    const path = `/ratings/${encodeURIComponent(movie.id)}`;
    change(
      path,
      (from, source) => ({
        ...from,
        ratings: put(
          from.ratings,
          movie.id,
          source
            ? source.ratings.find((item) => item.movie.id === movie.id)
            : rating
              ? { movie, rating }
              : undefined,
        ),
      }),
      () => (rating ? call(path, "PUT", { rating }) : call(path, "DELETE")),
    );
  }

  function setListed(
    list: "watchlist" | "hidden",
    movie: Movie,
    wanted: boolean,
  ) {
    const path = `/${list}/${encodeURIComponent(movie.id)}`;
    const isOn = (movies: Movie[]) => movies.some(({ id }) => id === movie.id);
    change(
      path,
      (from, source) => ({
        ...from,
        [list]: [
          ...((source ? isOn(source[list]) : wanted) ? [movie] : []), // newest first
          ...from[list].filter(({ id }) => id !== movie.id),
        ],
      }),
      () => call(path, wanted ? "PUT" : "DELETE"),
    );
  }

  function forget() {
    const before = current.current;
    setProblem(null);
    show(NOTHING);
    if (isDemo) {
      writeLocal(NOTHING);
      return;
    }
    queue.current = queue.current.then(async () => {
      try {
        await call("", "DELETE");
        confirmed.current = NOTHING;
      } catch {
        show(before);
        setProblem("Your data couldn’t be deleted. Please try again.");
      }
    });
  }

  return { ...saved, ready, problem, setRating, setListed, forget };
}
