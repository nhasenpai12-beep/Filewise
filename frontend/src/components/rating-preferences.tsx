"use client";

import { useState } from "react";
import {
  ChevronDown,
  Plus,
  SlidersHorizontal,
  Star,
  Trash2,
} from "lucide-react";
import { MovieSearch } from "./movie-search";
import type { Movie } from "@/lib/types";
import type { SavedRating } from "@/lib/use-saved";

export function RatingPreferences({
  ratings,
  onRate,
  disabled,
  dirty,
}: {
  ratings: SavedRating[];
  onRate: (movie: Movie, rating: number | null) => void;
  disabled: boolean;
  dirty: boolean;
}) {
  const [movie, setMovie] = useState<Movie | null>(null);
  const [score, setScore] = useState(5);

  function addRating() {
    if (!movie) return;
    onRate(movie, score);
    setMovie(null);
  }

  return (
    <details className="grained mt-16 bg-paper-2">
      <summary className="group flex min-h-24 items-center gap-4 px-6 py-6 sm:px-8">
        <SlidersHorizontal
          size={20}
          strokeWidth={1.5}
          className="shrink-0 text-muted"
          aria-hidden="true"
        />
        <div className="flex-1">
          <span className="caps caps-400 block text-title">
            Personalize with your ratings
          </span>
          <span className="mt-1.5 block text-sm text-muted">
            A few favorites can make your next picks feel more like you.
          </span>
        </div>
        {ratings.length > 0 && (
          <span className="text-sm text-muted tabular-nums">
            {ratings.length} rated
          </span>
        )}
        <ChevronDown
          size={17}
          className="disclosure-chevron shrink-0 text-muted transition-transform"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-rule px-6 pt-6 pb-8 sm:px-8">
        <p className="mb-6 max-w-[65ch] text-ink-2">
          Rate films from 1 to 5 stars, here or right on your picks. We’ll leave
          rated films out of your picks. Best match and Fans also liked use your
          ratings; Similar style only looks at the films you chose.
        </p>
        <div className="grid items-end gap-4 sm:grid-cols-[minmax(0,1fr)_auto_auto]">
          <MovieSearch
            value={movie}
            onChange={setMovie}
            label="Movie to rate"
            disabled={disabled}
          />
          <fieldset disabled={disabled}>
            <legend className="mb-2 text-sm text-muted">Your rating</legend>
            <StarRating value={score} onChange={setScore} name="New movie" />
          </fieldset>
          <button
            type="button"
            disabled={!movie || disabled}
            onClick={addRating}
            className="btn btn--quiet"
          >
            <Plus size={16} strokeWidth={1.5} aria-hidden="true" />
            {ratings.some((item) => item.movie.id === movie?.id)
              ? "Update rating"
              : "Add rating"}
          </button>
        </div>
        {ratings.length > 0 && (
          <ul className="mt-6 border-t border-rule">
            {ratings.map(({ movie: rated, rating }) => (
              <li
                key={rated.id}
                className="flex flex-wrap items-center gap-2 border-b border-rule py-2"
              >
                <span className="min-w-36 flex-1">
                  {rated.title}{" "}
                  <span className="ml-1 text-sm text-muted tabular-nums">
                    {rated.year}
                  </span>
                </span>
                <fieldset disabled={disabled}>
                  <legend className="sr-only">Rating for {rated.title}</legend>
                  <StarRating
                    value={rating}
                    name={rated.title}
                    onChange={(next) => onRate(rated, next)}
                  />
                </fieldset>
                <button
                  type="button"
                  disabled={disabled}
                  aria-label={`Remove rating for ${rated.title}`}
                  className="btn btn--icon"
                  onClick={() => onRate(rated, null)}
                >
                  <Trash2 size={16} strokeWidth={1.5} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
        {dirty && (
          <p role="status" className="mt-4 text-ink-2">
            Ratings updated. Recommend again to refresh your picks.
          </p>
        )}
      </div>
    </details>
  );
}

export function StarRating({
  value,
  onChange,
  name,
  compact = false,
}: {
  value: number;
  onChange: (value: number) => void;
  name: string;
  compact?: boolean;
}) {
  return (
    <div className={`flex items-center ${compact ? "" : "min-h-12"}`}>
      {[1, 2, 3, 4, 5].map((star) => (
        <button
          key={star}
          type="button"
          aria-label={`${name}: ${star} ${star === 1 ? "star" : "stars"}`}
          aria-pressed={star === value}
          onClick={() => onChange(star)}
          data-on={star <= value}
          className={`star ${compact ? "h-11 w-8" : "h-12 w-9"}`}
        >
          <Star size={compact ? 17 : 20} strokeWidth={1.5} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
