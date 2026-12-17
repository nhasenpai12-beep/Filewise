"use client";

import { useEffect, useId, useRef, useState } from "react";
import Image from "next/image";
import {
  Check,
  ChevronDown,
  Film,
  LoaderCircle,
  Search,
  X,
} from "lucide-react";
import { searchMovies } from "@/lib/recommendations";
import type { Movie } from "@/lib/types";

export function MovieSearch({
  value,
  onChange,
  label = "A movie you love",
  disabled = false,
}: {
  value: Movie | null;
  onChange: (movie: Movie | null) => void;
  label?: string;
  disabled?: boolean;
}) {
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Movie[]>([]);
  const [fuzzy, setFuzzy] = useState(false);
  const [active, setActive] = useState(-1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (open && active >= 0)
      document
        .getElementById(`${id}-option-${active}`)
        ?.scrollIntoView({ block: "nearest" });
  }, [active, open, id]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setLoading(true);
      setError(false);
      setItems([]);
      setActive(-1);
      try {
        const found = await searchMovies(query, controller.signal);
        if (!controller.signal.aborted) {
          setItems(found.items);
          setFuzzy(found.fuzzy);
        }
      } catch {
        if (!controller.signal.aborted) setError(true);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, open]);

  function choose(movie: Movie) {
    onChange(movie);
    setOpen(false);
    setQuery("");
    setActive(-1);
    inputRef.current?.focus();
  }
  function beginSearch() {
    setQuery("");
    setItems([]);
    setLoading(true);
    setActive(-1);
    setOpen(true);
  }

  return (
    <div
      className="relative min-w-0"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <label htmlFor={id} className="mb-2 block text-sm text-muted">
        {label}
      </label>
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-[15px] left-4 z-[1] text-muted"
          size={17}
          aria-hidden="true"
        />
        <input
          ref={inputRef}
          id={id}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-activedescendant={
            open && active >= 0 ? `${id}-option-${active}` : undefined
          }
          autoComplete="off"
          disabled={disabled}
          className="field pr-20 pl-11"
          placeholder="Search for a movie…"
          value={
            open
              ? query
              : value
                ? `${value.title}${value.year ? ` (${value.year})` : ""}`
                : ""
          }
          onClick={() => {
            if (!open) beginSearch();
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            setItems([]);
            setActive(-1);
            setLoading(true);
            setOpen(true);
            onChange(null);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              if (!open) beginSearch();
              else
                setActive((index) =>
                  event.key === "ArrowDown"
                    ? Math.min(index + 1, items.length - 1)
                    : Math.max(index - 1, 0),
                );
            } else if (event.key === "Enter" && open) {
              event.preventDefault();
              if (items[active]) choose(items[active]);
            } else if (event.key === "Escape") {
              event.preventDefault();
              setOpen(false);
            }
          }}
        />
        {value && !disabled && (
          <button
            type="button"
            aria-label={`Clear ${label.toLowerCase()}`}
            className="absolute top-0 right-8 flex h-12 w-11 items-center justify-center text-muted transition-colors hover:text-ink active:translate-y-px"
            onClick={() => {
              onChange(null);
              beginSearch();
              inputRef.current?.focus();
            }}
          >
            <X size={14} />
          </button>
        )}
        <ChevronDown
          size={16}
          className="pointer-events-none absolute top-4 right-4 text-muted"
          aria-hidden="true"
        />
      </div>
      {open && (
        <div className="absolute top-full z-[100] mt-1 w-full overflow-hidden border border-field-edge bg-paper-2">
          <div role="status" className="px-4 pt-3 text-sm text-muted">
            {loading ? (
              <span className="flex items-center gap-2">
                <LoaderCircle size={14} className="keep-motion animate-spin" />
                Searching movies…
              </span>
            ) : error ? (
              "Couldn’t search movies. Type to try again."
            ) : items.length === 0 ? (
              "No movies found. Try another title."
            ) : fuzzy ? (
              "No exact match. Did you mean:"
            ) : (
              `${items.length} ${items.length === 1 ? "movie" : "movies"} found`
            )}
          </div>
          <ul
            id={`${id}-list`}
            role="listbox"
            aria-label="Movie search results"
            className="max-h-80 overflow-y-auto p-1.5"
          >
            {items.map((movie, index) => (
              <li
                key={movie.id}
                id={`${id}-option-${index}`}
                role="option"
                aria-selected={value?.id === movie.id}
                className={`flex min-h-14 cursor-pointer items-center gap-3 px-2 py-1 ${index === active ? "bg-paper-3" : "hover:bg-paper-3"}`}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(movie)}
              >
                <SearchThumb key={movie.id} movie={movie} />
                <span className="min-w-0 flex-1">
                  {movie.title}{" "}
                  <span className="ml-1 text-muted">{movie.year}</span>
                </span>
                {value?.id === movie.id && (
                  <Check size={16} className="text-accent" aria-hidden="true" />
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function SearchThumb({ movie }: { movie: Movie }) {
  const [failed, setFailed] = useState(false);
  const src = movie.posterUrl ?? movie.backdropUrl;
  return (
    <span className="relative flex h-12 w-8 shrink-0 items-center justify-center overflow-hidden bg-paper text-muted">
      {src && !failed ? (
        <Image
          src={src}
          alt=""
          fill
          unoptimized
          sizes="32px"
          className="object-cover"
          onError={() => setFailed(true)}
        />
      ) : (
        <Film size={14} aria-hidden="true" />
      )}
    </span>
  );
}
