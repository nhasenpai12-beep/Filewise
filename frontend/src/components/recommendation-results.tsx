"use client";

import { useState, type CSSProperties } from "react";
import { ChevronDown, Film } from "lucide-react";
import { formatTitles } from "@/lib/format";
import { methodNames, type RecommendationResponse } from "@/lib/types";
import { FeaturedMovie } from "./featured-movie";
import { LoadingSteps } from "./loading-steps";
import type { MovieActionHandlers } from "./movie-actions";
import { MovieCard } from "./movie-card";

const INITIAL_VISIBLE = 4; // the top pick plus three cards

/** Fades a block in after `order` earlier ones, so results arrive one by one. */
const revealAt = (order: number) =>
  ({ "--reveal-order": order }) as CSSProperties;

export function RecommendationResults({
  data,
  loading,
  steps,
  actions,
  filtersUsed,
  onClearFilters,
}: {
  data: RecommendationResponse | null;
  loading: boolean;
  steps: string[];
  actions: MovieActionHandlers;
  filtersUsed: string[];
  onClearFilters: () => void;
}) {
  const [expanded, setExpanded] = useState(false);

  if (loading)
    return (
      <section
        aria-label="Finding recommendations"
        aria-busy="true"
        className="space-y-8"
      >
        <div className="grained bg-paper-2 p-6 sm:p-8">
          <p className="caps caps-400 mb-5 text-title">Working on it</p>
          <LoadingSteps steps={steps} />
        </div>
        <div className="h-[320px] animate-pulse bg-paper-2" />
        <div className="grid gap-8 sm:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="aspect-[2/3] animate-pulse bg-paper-2" />
          ))}
        </div>
      </section>
    );
  if (!data)
    return (
      <div className="grained flex min-h-80 flex-col justify-end gap-6 bg-paper-2 p-8 sm:p-10">
        <Film
          size={28}
          strokeWidth={1}
          className="text-muted"
          aria-hidden="true"
        />
        <p className="caps caps-200 max-w-[26ch] text-section text-balance text-ink-2">
          Choose a movie to get recommendations.
        </p>
      </div>
    );

  const visible = expanded ? data.items : data.items.slice(0, INITIAL_VISIBLE);
  const hidden = data.items.length - visible.length;
  return (
    <section aria-labelledby="results-heading">
      <div
        className="reveal mb-8 flex flex-wrap items-end justify-between gap-x-6 gap-y-3"
        style={revealAt(0)}
      >
        <div className="min-w-0">
          <h2
            id="results-heading"
            className="caps caps-200 max-w-none text-section"
          >
            Because you chose{" "}
            <span className="text-ink">
              {formatTitles(data.seedMovies.map((movie) => movie.title))}
            </span>
          </h2>
          <p className="mt-3 flex flex-wrap items-center gap-x-3 text-sm text-muted">
            <span>{methodNames[data.appliedMethod]}</span>
            <span aria-hidden="true" className="h-3.5 w-px bg-rule" />
            <span>
              {data.items.length} ranked{" "}
              {data.items.length === 1 ? "recommendation" : "recommendations"}
            </span>
            {filtersUsed.length > 0 && (
              <>
                <span aria-hidden="true" className="h-3.5 w-px bg-rule" />
                <span>{filtersUsed.join(", ")}</span>
              </>
            )}
          </p>
        </div>
        {data.isDemo && (
          <span className="text-sm text-muted">
            A preview of your next movie night
          </span>
        )}
      </div>
      {data.items.length === 0 ? (
        <div className="grained bg-paper-2 px-8 py-16 text-ink-2">
          {filtersUsed.length > 0 ? (
            <div className="flex flex-wrap items-center gap-4">
              <p className="flex-1">
                No films fit all of your filters. Try fewer of them.
              </p>
              <button
                type="button"
                className="btn btn--quiet btn--small"
                onClick={onClearFilters}
              >
                Clear filters and search again
              </button>
            </div>
          ) : (
            "No recommendations found. Try another movie or method."
          )}
        </div>
      ) : (
        <>
          <div className="reveal" style={revealAt(1)}>
            <FeaturedMovie item={data.items[0]} actions={actions} />
          </div>
          <p className="mt-8 text-sm text-ink-2">
            Seen any of these? Tap the stars and your next picks will fit you
            better.
          </p>
          {visible.length > 1 && (
            <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-x-8 gap-y-14 sm:grid-cols-[repeat(2,minmax(0,1fr))] lg:grid-cols-[repeat(3,minmax(0,1fr))]">
              {visible.slice(1).map((item, index) => (
                <div
                  key={item.movie.id}
                  className="reveal min-w-0"
                  // Cards from "Show more" start right away instead of after the first batch.
                  style={revealAt(
                    index < INITIAL_VISIBLE - 1
                      ? index + 2
                      : index - INITIAL_VISIBLE + 1,
                  )}
                >
                  <MovieCard item={item} actions={actions} />
                </div>
              ))}
            </div>
          )}
          {hidden > 0 && (
            <div className="mt-12 border-t border-rule pt-6">
              <button
                type="button"
                onClick={() => setExpanded(true)}
                className="btn btn--quiet"
              >
                Show {hidden} more
                <ChevronDown size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
          )}
        </>
      )}
      {data.fallbackReason && (
        <p className="mt-8 max-w-3xl text-sm text-muted">
          {data.fallbackReason}
        </p>
      )}
    </section>
  );
}
