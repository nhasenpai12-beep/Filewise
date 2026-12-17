import { ChevronDown, LoaderCircle, Plus, Sparkles, X } from "lucide-react";
import { FilmFilters } from "./film-filters";
import { MovieSearch } from "./movie-search";
import {
  MAX_SEEDS,
  methodDescriptions,
  methodNames,
  type Filters,
  type Method,
  type Movie,
} from "@/lib/types";

/** One search box per chosen film. `null` is a box still waiting for one. */
export type Slots = { key: number; movie: Movie | null }[];
const ORDER = ["First", "Second", "Third"];

export function RecommendationForm({
  slots,
  method,
  filters,
  isDemo,
  loading,
  onSlotsChange,
  onFiltersChange,
  onMethodChange,
  onSubmit,
}: {
  slots: Slots;
  method: Method;
  filters: Filters;
  isDemo: boolean;
  loading: boolean;
  onSlotsChange: (slots: Slots) => void;
  onFiltersChange: (filters: Filters) => void;
  onMethodChange: (method: Method) => void;
  onSubmit: () => void;
}) {
  const hasMovie = slots.some((slot) => slot.movie);
  const [first, ...others] = slots;
  const choose = (key: number) => (movie: Movie | null) =>
    onSlotsChange(
      slots.map((slot) => (slot.key === key ? { key, movie } : slot)),
    );

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (hasMovie && !loading) onSubmit();
      }}
      className="mb-16 border-t border-rule pt-6"
    >
      <div className="grid items-end gap-4 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:grid-cols-[minmax(0,1fr)_280px_240px]">
        <MovieSearch
          value={first.movie}
          onChange={choose(first.key)}
          disabled={loading}
        />
        <div>
          <label htmlFor="method" className="mb-2 block text-sm text-muted">
            Recommendation method
          </label>
          <div className="relative">
            <select
              id="method"
              className="field appearance-none pr-10 pl-4"
              value={method}
              disabled={loading}
              onChange={(event) => onMethodChange(event.target.value as Method)}
              aria-describedby="method-help"
            >
              {Object.entries(methodNames).map(([value, title]) => (
                <option key={value} value={value}>
                  {title}
                </option>
              ))}
            </select>
            <ChevronDown
              size={16}
              className="pointer-events-none absolute top-4 right-4 text-muted"
              aria-hidden="true"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={!hasMovie || loading}
          aria-busy={loading}
          className="btn btn--primary w-full sm:col-span-2 lg:col-span-1"
        >
          {loading ? (
            <LoaderCircle
              size={18}
              className="keep-motion animate-spin"
              aria-hidden="true"
            />
          ) : (
            <Sparkles size={18} strokeWidth={1.5} aria-hidden="true" />
          )}
          {loading ? "Finding movies…" : "Recommend movies"}
        </button>
      </div>
      <p id="method-help" className="mt-3 min-h-[1lh] text-sm text-muted">
        {methodDescriptions[method]}
      </p>
      {others.length > 0 && (
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {others.map(({ key, movie }, index) => (
            <div key={key} className="flex items-end gap-1">
              <div className="min-w-0 flex-1">
                <MovieSearch
                  value={movie}
                  onChange={choose(key)}
                  label={`${ORDER[index + 1]} movie you love`}
                  disabled={loading}
                />
              </div>
              <button
                type="button"
                disabled={loading}
                aria-label={`Remove ${ORDER[index + 1].toLowerCase()} movie`}
                className="btn btn--icon mb-0.5"
                onClick={() =>
                  onSlotsChange(slots.filter((slot) => slot.key !== key))
                }
              >
                <X size={16} strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      )}
      {slots.length < MAX_SEEDS && slots.every((slot) => slot.movie) && (
        <button
          type="button"
          disabled={loading}
          className="btn btn--quiet btn--small mt-3"
          onClick={() =>
            onSlotsChange([
              ...slots,
              { key: Math.max(...slots.map((s) => s.key)) + 1, movie: null },
            ])
          }
        >
          <Plus size={15} strokeWidth={1.5} aria-hidden="true" />
          Add another film
        </button>
      )}
      <FilmFilters
        filters={filters}
        onChange={onFiltersChange}
        isDemo={isDemo}
        disabled={loading}
      />
    </form>
  );
}
