"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, RefreshCw, RotateCcw, Star } from "lucide-react";
import { DEFAULT_COUNTRY, loadCountry } from "@/lib/country";
import {
  clearedFilters,
  describeFilters,
  loadServices,
  noFilters,
  saveServices,
} from "@/lib/filters";
import { formatTitles } from "@/lib/format";
import { getRecommendations } from "@/lib/recommendations";
import {
  type Filters,
  type Method,
  type Movie,
  type RecommendationRequest,
  type RecommendationResponse,
} from "@/lib/types";
import { useSaved } from "@/lib/use-saved";
import { RecommendationForm, type Slots } from "./recommendation-form";
import { RecommendationResults } from "./recommendation-results";
import { RatingPreferences } from "./rating-preferences";
import { SavedData } from "./saved-data";
import { Watchlist } from "./watchlist";
import type { MovieActionHandlers } from "./movie-actions";
import { ChatPanel } from "./chat-panel";
import { MovieDetails } from "./movie-details";
import { STEP_MS } from "./loading-steps";

const RESULT_LIMIT = 12;
const UNDO_MS = 10_000;
const CATALOG_SIZE = "17,000";
/** The steps the service really runs for this request, shown while it works. */
function stepsFor(
  request: RecommendationRequest,
  seeds: Movie[],
  isDemo: boolean,
): string[] {
  const title = formatTitles(seeds.map((seed) => seed.title));
  const count = request.ratings.length;
  const last = `Picking your top ${request.limit}`;
  if (isDemo)
    return [
      `Looking up ${title}`,
      "Comparing genres across the demo catalogue",
      last,
    ];
  if (request.method === "content_based")
    return [
      `Reading the genres, mood and themes of ${title}`,
      `Comparing with ${CATALOG_SIZE} films`,
      last,
    ];
  const steps = [`Finding viewers who loved ${title}`];
  if (count > 0)
    steps.push(`Weighing your ${count} ${count === 1 ? "rating" : "ratings"}`);
  steps.push(`Scoring ${CATALOG_SIZE} films with EASE and KNN`);
  if (request.method === "hybrid")
    steps.push("Comparing genres, mood and themes");
  steps.push(last);
  return steps;
}

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

export function RecommendationExperience({
  initialData,
  isDemo,
}: {
  initialData: RecommendationResponse | null;
  isDemo: boolean;
}) {
  const [slots, setSlots] = useState<Slots>([
    { key: 0, movie: initialData?.seedMovies[0] ?? null },
  ]);
  const [filters, setFilters] = useState<Filters>(noFilters(DEFAULT_COUNTRY));
  const [filtersUsed, setFiltersUsed] = useState<string[]>([]);
  const [method, setMethod] = useState<Method>("hybrid");
  const saved = useSaved(isDemo);
  const ratings = saved.ratings.map(({ movie, rating }) => ({
    movieId: movie.id,
    rating,
  }));
  const [usedRatings, setUsedRatings] = useState("[]");
  const dirty = saved.ready && JSON.stringify(ratings) !== usedRatings;
  const [data, setData] = useState(initialData);
  const [status, setStatus] = useState<
    "idle" | "loading" | "success" | "error"
  >(initialData ? "success" : "idle");
  const [announcement, setAnnouncement] = useState("");
  const [resultsVersion, setResultsVersion] = useState(0);
  const [chatOpen, setChatOpen] = useState(false);
  const [openMovie, setOpenMovie] = useState<Movie | null>(null);
  const [steps, setSteps] = useState<string[]>([]);
  const activeRequest = useRef<AbortController | null>(null);
  const lastRequest = useRef<{
    request: RecommendationRequest;
    seeds: Movie[];
  } | null>(null);
  const topUp = useRef<AbortController | null>(null);
  const [justHidden, setJustHidden] = useState<Movie | null>(null);
  const resultsRef = useRef<HTMLDivElement>(null);
  const loading = status === "loading";
  const ratingByMovie = new Map(
    ratings.map((item) => [item.movieId, item.rating]),
  );
  const hiddenIds = saved.hidden.map((movie) => movie.id);
  const watchlistIds = new Set(saved.watchlist.map((movie) => movie.id));
  const actions: MovieActionHandlers = {
    ratingFor: (movieId) => ratingByMovie.get(movieId),
    onRate: saved.setRating,
    inWatchlist: (movieId) => watchlistIds.has(movieId),
    onWatchLater: (movie, later) => saved.setListed("watchlist", movie, later),
    isHidden: (movieId) => hiddenIds.includes(movieId),
    onHide: hide,
    onMoreLikeThis: (next) => {
      setChatOpen(false);
      setSlots([{ key: 0, movie: next }]);
      void submit(requestFor([next]), [next]);
    },
    onOpenDetails: setOpenMovie,
    disabled: loading || !saved.ready,
  };
  const chosen = [
    ...new Map(
      slots.flatMap(({ movie }) => (movie ? [[movie.id, movie] as const] : [])),
    ).values(),
  ];
  const refreshSeeds = chosen.length > 0 ? chosen : (data?.seedMovies ?? []);

  const visibleData = data && {
    ...data,
    items: data.items
      .filter((item) => !hiddenIds.includes(item.movie.id))
      .slice(0, RESULT_LIMIT)
      .map((item, index) => ({ ...item, rank: index + 1 })),
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters({
        ...noFilters(loadCountry()),
        services: isDemo ? [] : loadServices(),
      });
    }, 0);
    return () => {
      clearTimeout(timer);
      activeRequest.current?.abort();
      topUp.current?.abort();
    };
  }, [isDemo]);

  useEffect(() => {
    if (!justHidden) return;
    const timer = setTimeout(() => setJustHidden(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [justHidden]);

  function requestFor(
    seeds: Movie[],
    using: Filters = filters,
  ): RecommendationRequest {
    return {
      seedMovieIds: seeds.map((seed) => seed.id),
      method,
      limit: RESULT_LIMIT,
      ratings,
      excludeRated: true,
      filters: using,
      hiddenMovieIds: hiddenIds,
    };
  }

  /** Take a film off the page, and quietly bring in another pick at the end. */
  function hide(movie: Movie, hidden: boolean) {
    saved.setListed("hidden", movie, hidden);
    if (!hidden) {
      setJustHidden(null);
      return;
    }
    setJustHidden(movie);
    setAnnouncement(`${movie.title} won’t be recommended again.`);
    if (!data?.items.some((item) => item.movie.id === movie.id)) return;
    resultsRef.current?.focus({ preventScroll: true }); // its button is gone
    const last = lastRequest.current?.request ?? requestFor(data.seedMovies);
    topUp.current?.abort();
    const controller = new AbortController();
    topUp.current = controller;
    const hiddenMovieIds = [...hiddenIds, movie.id];
    getRecommendations({ ...last, hiddenMovieIds }, controller.signal)
      .then(({ items }) => {
        if (controller.signal.aborted) return;
        setData((shown) => {
          if (!shown) return shown;
          const known = new Set(shown.items.map((item) => item.movie.id));
          const more = items.filter((item) => !known.has(item.movie.id));
          return { ...shown, items: [...shown.items, ...more] };
        });
      })
      .catch(() => {
        /* The list is just one film shorter. */
      });
  }

  function revealResults() {
    const element = resultsRef.current;
    if (!element) return;
    const { top } = element.getBoundingClientRect();
    if (top >= 0 && top <= window.innerHeight * 0.5) return;
    const reduceMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    element.scrollIntoView({
      behavior: reduceMotion ? "auto" : "smooth",
      block: "start",
    });
  }

  async function submit(request: RecommendationRequest, seeds: Movie[]) {
    activeRequest.current?.abort();
    topUp.current?.abort();
    setJustHidden(null);
    const controller = new AbortController();
    activeRequest.current = controller;
    lastRequest.current = { request, seeds };
    const nextSteps = stepsFor(request, seeds, isDemo);
    setSteps(nextSteps);
    setStatus("loading");
    setAnnouncement("Finding movies…");
    revealResults();
    try {
      // Every step gets its moment on screen, even when the answer is instant.
      const [result] = await Promise.all([
        getRecommendations(request, controller.signal),
        wait(nextSteps.length * STEP_MS),
      ]);
      if (controller.signal.aborted) return;
      setData(result);
      setResultsVersion((version) => version + 1);
      setStatus("success");
      setUsedRatings(JSON.stringify(request.ratings));
      setFiltersUsed(request.filters ? describeFilters(request.filters) : []);
      setAnnouncement(
        `${result.items.length} recommendations found for ${formatTitles(result.seedMovies.map((seed) => seed.title))}. ${result.fallbackReason ?? ""}`,
      );
    } catch {
      if (controller.signal.aborted) return;
      setStatus("error");
      setAnnouncement("We couldn’t load recommendations. Try again.");
    }
  }

  return (
    <>
      <RecommendationForm
        slots={slots}
        method={method}
        filters={filters}
        isDemo={isDemo}
        loading={loading}
        onSlotsChange={setSlots}
        onFiltersChange={setFilters}
        onMethodChange={setMethod}
        onSubmit={() => {
          if (chosen.length > 0) void submit(requestFor(chosen), chosen);
        }}
      />
      <p
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
      >
        {announcement}
      </p>
      {status === "error" && (
        <div
          className="mb-8 flex flex-wrap items-center gap-4 border-l-2 border-error bg-paper-2 px-5 py-4"
          role="alert"
        >
          <AlertCircle
            size={20}
            strokeWidth={1.5}
            className="text-error"
            aria-hidden="true"
          />
          <p className="flex-1">We couldn’t load recommendations. Try again.</p>
          <button
            type="button"
            className="btn btn--quiet btn--small"
            onClick={() => {
              if (lastRequest.current)
                void submit(
                  lastRequest.current.request,
                  lastRequest.current.seeds,
                );
            }}
          >
            <RotateCcw size={15} strokeWidth={1.5} aria-hidden="true" />
            Retry
          </button>
          {data && (
            <p className="w-full text-sm text-muted">
              Showing previous results for{" "}
              {formatTitles(data.seedMovies.map((seed) => seed.title))}.
            </p>
          )}
        </div>
      )}
      <div ref={resultsRef} tabIndex={-1} className="scroll-mt-8 outline-none">
        {dirty && data && !loading && refreshSeeds.length > 0 && (
          <div
            role="status"
            className="mb-8 flex flex-wrap items-center gap-4 bg-paper-2 px-5 py-4"
          >
            <Star
              size={18}
              strokeWidth={1.5}
              className="fill-rating text-rating"
              aria-hidden="true"
            />
            <p className="flex-1">
              Your ratings changed. Refresh to see picks that use them.
            </p>
            <button
              type="button"
              className="btn btn--quiet btn--small"
              onClick={() =>
                void submit(requestFor(refreshSeeds), refreshSeeds)
              }
            >
              <RefreshCw size={15} strokeWidth={1.5} aria-hidden="true" />
              Refresh picks
            </button>
          </div>
        )}
        <RecommendationResults
          key={resultsVersion}
          data={visibleData}
          loading={loading}
          steps={steps}
          actions={actions}
          filtersUsed={filtersUsed}
          onClearFilters={() => {
            const cleared = clearedFilters(filters);
            setFilters(cleared);
            saveServices([]);
            void submit(requestFor(refreshSeeds, cleared), refreshSeeds);
          }}
        />
      </div>
      {justHidden && !saved.problem && (
        <p className="fixed bottom-24 left-1/2 z-[200] flex w-max max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-4 border border-field-edge bg-paper-2 px-5 py-2">
          <span>{formatTitles([justHidden.title])} won’t be shown again.</span>
          <button
            type="button"
            className="text-link min-h-11"
            onClick={() => hide(justHidden, false)}
          >
            Undo
          </button>
        </p>
      )}
      {saved.problem && (
        <p
          role="alert"
          className="fixed bottom-24 left-1/2 z-[200] w-max max-w-[calc(100vw-2rem)] -translate-x-1/2 border border-error bg-paper-2 px-5 py-3"
        >
          {saved.problem}
        </p>
      )}
      <Watchlist movies={saved.watchlist} actions={actions} />
      <RatingPreferences
        ratings={saved.ratings}
        onRate={saved.setRating}
        disabled={!saved.ready || loading}
        dirty={dirty}
      />
      <SavedData
        isDemo={isDemo}
        hasData={
          saved.ratings.length + saved.watchlist.length + saved.hidden.length >
          0
        }
        hidden={saved.hidden}
        onRestore={(movie) => hide(movie, false)}
        disabled={!saved.ready || loading}
        onForget={saved.forget}
      />
      {data?.isDemo && (
        <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted">
          <li>Example recommendations</li>
          <li>Demo data</li>
          <li>Original placeholder artwork</li>
        </ul>
      )}
      <ChatPanel
        open={chatOpen}
        onOpenChange={setChatOpen}
        ratings={ratings}
        hiddenMovieIds={hiddenIds}
        actions={actions}
      />
      {openMovie && (
        <MovieDetails
          movie={openMovie}
          isDemo={isDemo}
          actions={actions}
          onClose={() => setOpenMovie(null)}
        />
      )}
    </>
  );
}
