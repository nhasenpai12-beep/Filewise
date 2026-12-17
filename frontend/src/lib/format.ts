import type { Movie } from "./types";

const genreLabels: Record<string, string> = {
  "Sci-Fi": "Sci-fi",
  "Film-Noir": "Film noir",
  Children: "Family",
};

export function formatGenre(genre: string) {
  return genreLabels[genre] ?? genre;
}

// "Star Wars: Episode V - The Empire" -> keeps the dash off the start of a line.
export function formatTitle(title: string) {
  return title.replace(/ - /g, " – ");
}

const list = new Intl.ListFormat("en-GB"); // "A, B and C"
export const formatTitles = (titles: string[]) =>
  list.format(titles.map(formatTitle));

export function movieMeta(movie: Movie) {
  return [movie.year, ...movie.genres.map(formatGenre)]
    .filter(Boolean)
    .join(" · ");
}

export function movieGenres(movie: Movie) {
  return movie.genres.map(formatGenre).join(", ");
}

export function formatRuntime(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return [hours && `${hours}h`, rest && `${rest}m`].filter(Boolean).join(" ");
}
