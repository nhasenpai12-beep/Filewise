"use client";

import Image from "next/image";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";
import {
  ExternalLink,
  Play,
  RotateCcw,
  Square,
  UserRound,
  X,
} from "lucide-react";
import { countryName, loadCountry, saveCountry } from "@/lib/country";
import { formatRuntime, formatTitle } from "@/lib/format";
import {
  movieDetailsSchema,
  type Movie,
  type MovieDetails as Details,
  type WatchProvider,
} from "@/lib/types";
import { MovieArtwork } from "./movie-artwork";
import {
  MovieActions,
  MovieMeta,
  type MovieActionHandlers,
} from "./movie-actions";
import { PosterButton } from "./poster-button";

type Trailer = { movieId: string; key: string | null }; // null: there isn't one

/** The popup for one film. Similar films swap its contents in place. */
export function MovieDetails({
  movie,
  isDemo,
  actions,
  onClose,
}: {
  movie: Movie;
  isDemo: boolean;
  actions: MovieActionHandlers;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  const [country, setCountry] = useState(loadCountry);
  const [trailer, setTrailer] = useState<Trailer | null>(null);
  const [wantsTrailer, setPlaying] = useState(false);
  const trailerReady = trailer?.movieId === movie.id;
  const trailerKey = trailerReady ? trailer.key : null;
  const playing = wantsTrailer && trailerKey !== null;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTo({ top: 0 });
    headingRef.current?.focus({ preventScroll: true });
  }, [movie.id]);

  // Closing the element itself lets the browser hand focus back to the poster.
  const close = () => dialogRef.current?.close();

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="details-dialog"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div className="sticky top-0 z-[2] h-0">
        <button
          type="button"
          aria-label="Close details"
          onClick={close}
          className="btn btn--icon details-close absolute top-3 right-3"
        >
          <X size={20} strokeWidth={1.5} aria-hidden="true" />
        </button>
      </div>
      {playing ? (
        // Nothing is asked of YouTube until the visitor presses play. The strip
        // above keeps the close button off the player's own controls.
        <div className="pt-16">
          <iframe
            src={`https://www.youtube-nocookie.com/embed/${trailerKey}?autoplay=1&rel=0`}
            title={`Trailer for ${movie.title}`}
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            referrerPolicy="strict-origin-when-cross-origin"
            className="aspect-video w-full border-0 bg-paper-2"
          />
        </div>
      ) : (
        <div className="relative aspect-video max-h-[46dvh] w-full overflow-hidden bg-paper-2">
          <MovieArtwork key={movie.id} movie={movie} variant="backdrop" />
          <div className="details-scrim absolute inset-0" />
        </div>
      )}
      <div
        className={`relative space-y-8 px-5 pb-10 sm:px-10 ${playing ? "mt-6" : "-mt-12 sm:-mt-16"}`}
      >
        <header>
          <h2
            id={titleId}
            ref={headingRef}
            tabIndex={-1}
            className="caps caps-400 max-w-none text-display-s outline-none"
          >
            {formatTitle(movie.title)}
          </h2>
          <MovieMeta movie={movie} className="mt-3 text-ink-2" />
          <div className="mt-5 flex flex-wrap items-center gap-3">
            {!isDemo && (!trailerReady || trailerKey) && (
              <button
                type="button"
                disabled={!trailerReady}
                onClick={() => {
                  setPlaying(!playing);
                  dialogRef.current?.scrollTo({ top: 0 });
                }}
                className="btn btn--small"
              >
                {playing ? (
                  <Square size={14} strokeWidth={1.5} aria-hidden="true" />
                ) : (
                  <Play size={15} strokeWidth={1.5} aria-hidden="true" />
                )}
                {playing ? "Stop trailer" : "Watch trailer"}
              </button>
            )}
            <MovieActions
              movie={movie}
              {...actions}
              onMoreLikeThis={(next) => {
                close();
                actions.onMoreLikeThis(next);
              }}
              onHide={(film, hide) => {
                if (hide) close();
                actions.onHide(film, hide);
              }}
            />
          </div>
          {playing && (
            <p className="mt-4 text-sm text-muted">
              Not playing?{" "}
              <a
                href={`https://www.youtube.com/watch?v=${trailerKey}`}
                target="_blank"
                rel="noreferrer"
                className="text-link"
              >
                Open on YouTube
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            </p>
          )}
        </header>
        {isDemo ? (
          <p className="border-t border-rule pt-6 text-ink-2">
            The description, cast and where to watch need the connected movie
            service. This is the demo catalogue.
          </p>
        ) : (
          <DetailsBody
            key={movie.id}
            movie={movie}
            country={country}
            isHidden={actions.isHidden}
            onCountryChange={(next) => {
              setCountry(next);
              saveCountry(next);
            }}
            onTrailer={setTrailer}
            onOpen={(next) => {
              setPlaying(false);
              actions.onOpenDetails(next);
            }}
          />
        )}
      </div>
    </dialog>
  );
}

function DetailsBody({
  movie,
  country,
  isHidden,
  onCountryChange,
  onTrailer,
  onOpen,
}: {
  movie: Movie;
  country: string;
  isHidden: MovieActionHandlers["isHidden"];
  onCountryChange: (country: string) => void;
  onTrailer: Dispatch<SetStateAction<Trailer | null>>;
  onOpen: (movie: Movie) => void;
}) {
  const [details, setDetails] = useState<Details | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [finished, setFinished] = useState({ request: "", failed: false });
  const request = `${country}|${attempt}`;
  const loading = finished.request !== request;
  const failed = !loading && finished.failed;
  const retry = () => setAttempt((count) => count + 1);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(
          `/api/movies/${encodeURIComponent(movie.id)}?country=${country}`,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error("Details request failed");
        const next = movieDetailsSchema.parse(await response.json());
        if (controller.signal.aborted) return;
        setDetails(next);
        onTrailer({ movieId: movie.id, key: next.trailerKey ?? null });
        setFinished({ request, failed: false });
      } catch {
        if (controller.signal.aborted) return;
        setFinished({ request, failed: true });
        // Keep a trailer we already have: only the country lookup failed.
        onTrailer((known) =>
          known?.movieId === movie.id
            ? known
            : { movieId: movie.id, key: null },
        );
      }
    }
    void load();
    return () => controller.abort();
  }, [movie.id, country, request, onTrailer]);

  if (!details)
    return failed ? (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-4 border-l-2 border-error bg-paper-2 px-5 py-4"
      >
        <p className="flex-1">We couldn’t load the details for this film.</p>
        <RetryButton onClick={retry} />
      </div>
    ) : (
      <div role="status" className="space-y-3 border-t border-rule pt-6">
        <span className="sr-only">Loading details…</span>
        {["w-full", "w-11/12", "w-2/3"].map((width) => (
          <div
            key={width}
            className={`h-4 animate-pulse bg-paper-3 motion-reduce:animate-none ${width}`}
          />
        ))}
      </div>
    );

  const similar = details.similar.filter((other) => !isHidden(other.id));
  const facts = [
    details.runtime ? ["Runtime", formatRuntime(details.runtime)] : null,
    details.directors.length
      ? [
          details.directors.length > 1 ? "Directors" : "Director",
          details.directors.join(", "),
        ]
      : null,
    details.average
      ? [
          "Viewer rating",
          `${details.average.toFixed(1)} of 5, from ${details.ratingCount.toLocaleString("en")} ratings`,
        ]
      : null,
  ].filter((fact): fact is string[] => fact !== null);

  return (
    <>
      <section
        aria-label="About this film"
        className="border-t border-rule pt-6"
      >
        {details.tagline && (
          <p className="caps caps-200 mb-4 text-title text-ink-2">
            {details.tagline}
          </p>
        )}
        <p className="max-w-[68ch]">
          {details.overview ?? "There’s no description for this film yet."}
        </p>
        {facts.length > 0 && (
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
            {facts.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted">{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      <WhereToWatch
        details={details}
        country={country}
        loading={loading}
        failed={failed}
        onCountryChange={onCountryChange}
        onRetry={retry}
      />
      {details.cast.length > 0 && (
        <section aria-labelledby="details-cast">
          <h3 id="details-cast" className="caps caps-400 text-title">
            Cast
          </h3>
          <ul className="mt-4 grid grid-cols-2 gap-x-5 gap-y-4 sm:grid-cols-3">
            {details.cast.map((person, index) => (
              <li key={index} className="flex min-w-0 items-center gap-3">
                <span className="relative flex size-14 shrink-0 items-center justify-center overflow-hidden bg-paper-2 text-muted">
                  <UserRound size={20} strokeWidth={1} aria-hidden="true" />
                  {person.photoUrl && (
                    <Image
                      src={person.photoUrl}
                      alt=""
                      fill
                      unoptimized
                      sizes="56px"
                      className="object-cover object-top"
                    />
                  )}
                </span>
                <span className="min-w-0 text-sm leading-snug">
                  <span className="block break-words">{person.name}</span>
                  {person.character && (
                    <span className="block break-words text-muted">
                      {person.character}
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {similar.length > 0 && (
        <section aria-labelledby="details-similar">
          <h3 id="details-similar" className="caps caps-400 text-title">
            Similar movies
          </h3>
          <ul className="mt-4 grid grid-cols-3 gap-4 sm:grid-cols-6">
            {similar.map((other) => (
              <li key={other.id} className="min-w-0">
                <PosterButton
                  movie={other}
                  onOpen={onOpen}
                  className="w-full"
                />
                <p className="mt-2 text-sm leading-snug break-words">
                  {formatTitle(other.title)}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

const OFFERS = [
  ["stream", "Stream"],
  ["free", "Free"],
  ["rent", "Rent"],
  ["buy", "Buy"],
] as const;

function WhereToWatch({
  details,
  country,
  loading,
  failed,
  onCountryChange,
  onRetry,
}: {
  details: Details;
  country: string;
  loading: boolean;
  failed: boolean;
  onCountryChange: (country: string) => void;
  onRetry: () => void;
}) {
  const selectId = useId();
  const { watch } = details;
  const countries = [...new Set([country, ...details.countries])]
    .map((code) => ({ code, name: countryName(code) }))
    .sort((a, b) => a.name.localeCompare(b.name));
  const unavailable = failed || details.watchStatus === "unavailable";
  const others = details.countries.filter((code) => code !== country).length;

  return (
    <section aria-labelledby="details-watch" aria-busy={loading}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="details-watch" className="caps caps-400 text-title">
          Where to watch
        </h3>
        <div>
          <label htmlFor={selectId} className="sr-only">
            Country
          </label>
          <select
            id={selectId}
            value={country}
            onChange={(event) => onCountryChange(event.target.value)}
            className="field max-w-60 px-3"
          >
            {countries.map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div aria-live="polite" className="mt-4 border-t border-rule">
        {loading ? (
          <p className="py-4 text-muted">Checking {countryName(country)}…</p>
        ) : unavailable ? (
          <div className="flex flex-wrap items-center gap-4 py-4">
            <p className="flex-1">
              We couldn’t check where this film is showing.
            </p>
            <RetryButton onClick={onRetry} />
          </div>
        ) : watch ? (
          <>
            <dl>
              {OFFERS.filter(([kind]) => watch[kind].length > 0).map(
                ([kind, label]) => (
                  <div
                    key={kind}
                    className="grid grid-cols-[4.5rem_1fr] gap-3 border-b border-rule py-3"
                  >
                    <dt className="pt-1.5 text-sm text-muted">{label}</dt>
                    <dd className="flex flex-wrap gap-x-5 gap-y-2">
                      {watch[kind].map((provider) => (
                        <Provider key={provider.name} provider={provider} />
                      ))}
                    </dd>
                  </div>
                ),
              )}
            </dl>
            {watch.link && (
              <a
                href={watch.link}
                target="_blank"
                rel="noreferrer"
                className="text-link mt-4 inline-flex min-h-11 items-center gap-2"
              >
                See watch links on TMDB
                <ExternalLink size={15} strokeWidth={1.5} aria-hidden="true" />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            )}
          </>
        ) : (
          <p className="py-4 text-ink-2">
            No services listed in {countryName(country)}.
            {others > 0 &&
              ` It’s listed in ${others} other ${others === 1 ? "country" : "countries"}.`}
          </p>
        )}
      </div>
      <p className="mt-2 text-xs text-muted">Watch listings from JustWatch.</p>
    </section>
  );
}

function Provider({ provider }: { provider: WatchProvider }) {
  return (
    <span className="flex items-center gap-2 text-sm">
      {provider.logoUrl && (
        <Image
          src={provider.logoUrl}
          alt=""
          width={32}
          height={32}
          unoptimized
        />
      )}
      {provider.name}
    </span>
  );
}

function RetryButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      className="btn btn--quiet btn--small"
      onClick={onClick}
    >
      <RotateCcw size={15} strokeWidth={1.5} aria-hidden="true" />
      Retry
    </button>
  );
}
