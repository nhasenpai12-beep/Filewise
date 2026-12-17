import type { ReactNode } from "react";
import type { Movie } from "@/lib/types";
import { MovieArtwork } from "./movie-artwork";

/** A poster that opens the film's details. */
export function PosterButton({
  movie,
  onOpen,
  className = "",
  children,
}: {
  movie: Movie;
  onOpen: (movie: Movie) => void;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={`Details for ${movie.title}`}
      aria-haspopup="dialog"
      onClick={() => onOpen(movie)}
      className={`poster-button relative block aspect-[2/3] overflow-hidden bg-paper-2 ${className}`}
    >
      <MovieArtwork key={movie.id} movie={movie} variant="poster" />
      {children}
    </button>
  );
}
