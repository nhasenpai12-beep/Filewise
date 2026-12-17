import { formatGenre, formatRuntime } from "./format";
import type { Filters } from "./types";

export const GENRES = [
  "Action",
  "Adventure",
  "Animation",
  "Children",
  "Comedy",
  "Crime",
  "Documentary",
  "Drama",
  "Fantasy",
  "Film-Noir",
  "Horror",
  "Musical",
  "Mystery",
  "Romance",
  "Sci-Fi",
  "Thriller",
  "War",
  "Western",
];
export const DECADES = [
  2020, 2010, 2000, 1990, 1980, 1970, 1960, 1950, 1940, 1930, 1920,
];
export const RUNTIMES = [90, 120, 150];
const storageKey = "framewise:services:v1";

export const noFilters = (country: string): Filters => ({
  genres: [],
  country,
  services: [],
});

/** Everything off, the country kept. */
export const clearedFilters = ({ country }: Filters): Filters => ({
  ...noFilters(country),
  yearFrom: undefined,
  yearTo: undefined,
  maxRuntime: undefined,
});

/** The active filters in a few words each: ["Comedy or Horror", "2000s"]. */
export function describeFilters(filters: Filters): string[] {
  const parts = [];
  if (filters.genres.length > 0)
    parts.push(filters.genres.map(formatGenre).join(" or "));
  const { yearFrom, yearTo } = filters;
  const last = yearTo && yearTo - 9; // a decade is kept as its last year
  if (yearFrom && last)
    parts.push(yearFrom === last ? `${yearFrom}s` : `${yearFrom}s to ${last}s`);
  else if (yearFrom) parts.push(`${yearFrom}s or later`);
  else if (last) parts.push(`${last}s or earlier`);
  if (filters.maxRuntime)
    parts.push(`Up to ${formatRuntime(filters.maxRuntime)}`);
  if (filters.services.length > 0)
    parts.push(`On ${filters.services.join(" or ")}`);
  return parts;
}

export function loadServices(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    if (Array.isArray(saved))
      return saved.filter((name) => typeof name === "string").slice(0, 30);
  } catch {
    /* Storage is optional. */
  }
  return [];
}

export function saveServices(services: string[]) {
  try {
    localStorage.setItem(storageKey, JSON.stringify(services));
  } catch {
    /* The choice still holds until the page closes. */
  }
}
