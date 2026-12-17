"use client";

import Image from "next/image";
import { useState } from "react";
import { Film } from "lucide-react";
import type { Movie } from "@/lib/types";

export function MovieArtwork({
  movie,
  variant,
  priority = false,
}: {
  movie: Movie;
  variant: "backdrop" | "poster";
  priority?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const src =
    variant === "poster"
      ? (movie.posterUrl ?? movie.backdropUrl)
      : (movie.backdropUrl ?? movie.posterUrl);
  if (!src || failed)
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-paper-2 px-3 text-center text-muted">
        <Film
          size={variant === "poster" ? 24 : 32}
          strokeWidth={1}
          aria-hidden="true"
        />
        <span className="caps caps-400 text-lg">{movie.title}</span>
      </div>
    );
  return (
    <Image
      src={src}
      alt=""
      fill
      unoptimized
      priority={priority}
      sizes={
        variant === "backdrop"
          ? "(max-width: 1440px) 100vw, 1312px"
          : "(max-width: 640px) 100vw, 420px"
      }
      className="object-cover"
      onError={() => setFailed(true)}
    />
  );
}
