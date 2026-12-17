import { formatTitle } from "@/lib/format";
import type { RecommendationResponse } from "@/lib/types";
import {
  MovieActions,
  MovieMeta,
  ReasonChips,
  type MovieActionHandlers,
} from "./movie-actions";
import { PosterButton } from "./poster-button";

export function MovieCard({
  item,
  actions,
}: {
  item: RecommendationResponse["items"][number];
  actions: MovieActionHandlers;
}) {
  const { movie, rank, reasons } = item;
  return (
    <article className="flex min-w-0 flex-col">
      <PosterButton movie={movie} onOpen={actions.onOpenDetails}>
        <span className="poster-rank figure absolute top-0 left-0 z-[1] px-3 pt-2 pb-1 text-[2.25rem] text-ink">
          {String(rank).padStart(2, "0")}
        </span>
      </PosterButton>
      <h3 className="caps caps-400 mt-5 max-w-none text-title">
        {formatTitle(movie.title)}
      </h3>
      <MovieMeta movie={movie} className="mt-2 text-sm text-muted" />
      <div className="mt-4">
        <ReasonChips reasons={reasons} tone="card" />
      </div>
      <div className="mt-4">
        <MovieActions movie={movie} {...actions} />
      </div>
    </article>
  );
}
