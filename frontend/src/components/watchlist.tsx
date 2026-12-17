import { BookmarkX } from "lucide-react";
import { formatTitle } from "@/lib/format";
import type { Movie } from "@/lib/types";
import type { MovieActionHandlers } from "./movie-actions";
import { PosterButton } from "./poster-button";

export function Watchlist({
  movies,
  actions,
}: {
  movies: Movie[];
  actions: MovieActionHandlers;
}) {
  if (movies.length === 0) return null;
  return (
    <section aria-labelledby="watchlist-heading" className="mt-16">
      <div className="mb-6 flex items-baseline justify-between gap-4 border-t border-rule pt-6">
        <h2 id="watchlist-heading" className="caps caps-400 text-title">
          Your watchlist
        </h2>
        <span className="text-sm text-muted tabular-nums">
          {movies.length} {movies.length === 1 ? "film" : "films"}
        </span>
      </div>
      <ul className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-4 lg:grid-cols-6">
        {movies.map((movie) => (
          <li key={movie.id} className="min-w-0">
            <PosterButton
              movie={movie}
              onOpen={actions.onOpenDetails}
              className="w-full"
            />
            <div className="mt-2 flex items-start gap-1">
              <p className="min-w-0 flex-1 pt-2 text-sm">
                {formatTitle(movie.title)}{" "}
                <span className="text-muted tabular-nums">{movie.year}</span>
              </p>
              <button
                type="button"
                disabled={actions.disabled}
                aria-label={`Remove ${movie.title} from watchlist`}
                className="btn btn--icon shrink-0"
                onClick={() => actions.onWatchLater(movie, false)}
              >
                <BookmarkX size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
