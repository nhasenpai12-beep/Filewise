import { Info } from "lucide-react";
import { MovieArtwork } from "./movie-artwork";
import {
  MovieActions,
  MovieMeta,
  ReasonChips,
  type MovieActionHandlers,
} from "./movie-actions";
import { formatTitle } from "@/lib/format";
import type { RecommendationResponse } from "@/lib/types";

export function FeaturedMovie({
  item,
  actions,
}: {
  item: RecommendationResponse["items"][number];
  actions: MovieActionHandlers;
}) {
  const { movie, rank, reasons } = item;
  const longTitle = movie.title.length > 26;
  return (
    <article
      className="relative isolate flex min-h-[520px] overflow-hidden bg-paper-2 sm:min-h-[560px]"
      aria-labelledby="featured-title"
    >
      <MovieArtwork key={movie.id} movie={movie} variant="backdrop" priority />
      {/* A mouse shortcut: keyboards and screen readers use the Details button. */}
      <div
        className="absolute inset-0 cursor-pointer"
        onClick={() => actions.onOpenDetails(movie)}
      />
      <div className="feature-scrim pointer-events-none absolute inset-0" />
      <div className="pointer-events-none relative flex w-full flex-col justify-end gap-6 p-6 sm:max-w-[62%] sm:p-12">
        <span className="figure text-[4.5rem] text-ink-2">
          {String(rank).padStart(2, "0")}
        </span>
        <h3
          id="featured-title"
          className={`caps caps-200 max-w-none ${longTitle ? "feature-title--long" : "feature-title"}`}
        >
          {formatTitle(movie.title)}
        </h3>
        <MovieMeta movie={movie} className="text-ink-2" />
        <div className="pointer-events-auto max-w-[460px] space-y-5">
          <ReasonChips reasons={reasons} tone="overlay" />
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              aria-label={`Details for ${movie.title}`}
              aria-haspopup="dialog"
              onClick={() => actions.onOpenDetails(movie)}
              className="btn btn--small"
            >
              <Info size={15} strokeWidth={1.5} aria-hidden="true" />
              Details
            </button>
            <MovieActions movie={movie} {...actions} />
          </div>
        </div>
      </div>
    </article>
  );
}
