import { Bookmark, EyeOff, Sparkles } from "lucide-react";
import { movieGenres } from "@/lib/format";
import type { Movie } from "@/lib/types";
import { StarRating } from "./rating-preferences";

export type MovieActionHandlers = {
  ratingFor: (movieId: string) => number | undefined;
  onRate: (movie: Movie, rating: number) => void;
  inWatchlist: (movieId: string) => boolean;
  onWatchLater: (movie: Movie, later: boolean) => void;
  isHidden: (movieId: string) => boolean;
  onHide: (movie: Movie, hide: boolean) => void;
  onMoreLikeThis: (movie: Movie) => void;
  onOpenDetails: (movie: Movie) => void;
  disabled: boolean;
};

export function MovieMeta({
  movie,
  className = "",
}: {
  movie: Movie;
  className?: string;
}) {
  const genres = movieGenres(movie);
  return (
    <p className={`flex flex-wrap items-baseline gap-x-3 ${className}`}>
      {movie.year && <span className="tabular-nums">{movie.year}</span>}
      {movie.year && genres && (
        <span aria-hidden="true" className="h-3 w-px self-center bg-rule" />
      )}
      {genres && <span>{genres}</span>}
    </p>
  );
}

export function ReasonChips({
  reasons,
  tone,
}: {
  reasons: string[];
  tone: "overlay" | "card";
}) {
  return (
    <ul
      className={`border-t ${tone === "overlay" ? "border-ink/20 text-ink" : "border-rule text-ink-2"}`}
      aria-label="Why it’s recommended"
    >
      {reasons.map((reason) => (
        <li
          key={reason}
          className={`border-b py-2 text-sm ${tone === "overlay" ? "border-ink/20" : "border-rule"}`}
        >
          {reason}
        </li>
      ))}
    </ul>
  );
}

export function MovieActions({
  movie,
  ratingFor,
  onRate,
  inWatchlist,
  onWatchLater,
  isHidden,
  onHide,
  onMoreLikeThis,
  disabled,
}: Omit<MovieActionHandlers, "onOpenDetails"> & { movie: Movie }) {
  const later = inWatchlist(movie.id);
  const hidden = isHidden(movie.id);
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <button
        type="button"
        disabled={disabled}
        aria-label={`More like ${movie.title}`}
        onClick={() => onMoreLikeThis(movie)}
        className="btn btn--quiet btn--small"
      >
        <Sparkles size={15} strokeWidth={1.5} aria-hidden="true" />
        More like this
      </button>
      <button
        type="button"
        disabled={disabled}
        aria-pressed={later}
        aria-label={`Watchlist: ${movie.title}`}
        title={later ? "Remove from watchlist" : "Add to watchlist"}
        onClick={() => onWatchLater(movie, !later)}
        className="btn btn--icon"
      >
        <Bookmark
          size={18}
          strokeWidth={1.5}
          className={later ? "fill-rating text-rating" : ""}
          aria-hidden="true"
        />
      </button>
      <button
        type="button"
        disabled={disabled}
        aria-pressed={hidden}
        aria-label={`Not interested: ${movie.title}`}
        title={hidden ? "Show this film again" : "Not interested"}
        onClick={() => onHide(movie, !hidden)}
        className="btn btn--icon"
      >
        <EyeOff
          size={18}
          strokeWidth={1.5}
          className={hidden ? "text-accent" : ""}
          aria-hidden="true"
        />
      </button>
      <fieldset disabled={disabled} className="flex items-center">
        <legend className="sr-only">Your rating for {movie.title}</legend>
        <StarRating
          compact
          value={ratingFor(movie.id) ?? 0}
          name={`Rate ${movie.title}`}
          onChange={(rating) => onRate(movie, rating)}
        />
      </fieldset>
    </div>
  );
}
