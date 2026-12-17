import type {
  Movie,
  RecommendationRequest,
  RecommendationResponse,
} from "./types";
import { formatGenre } from "./format";

// MovieLens IDs. These original illustrations are placeholders, not film stills.
export const movies: Movie[] = [
  {
    id: "109487",
    title: "Interstellar",
    year: 2014,
    genres: ["Sci-fi", "Adventure", "Drama"],
    backdropUrl: "/artwork/interstellar.svg",
  },
  {
    id: "134130",
    title: "The Martian",
    year: 2015,
    genres: ["Sci-fi", "Adventure", "Drama"],
    backdropUrl: "/artwork/martian.svg",
  },
  {
    id: "164179",
    title: "Arrival",
    year: 2016,
    genres: ["Sci-fi", "Drama", "Mystery"],
    backdropUrl: "/artwork/arrival.svg",
  },
  {
    id: "79132",
    title: "Inception",
    year: 2010,
    genres: ["Sci-fi", "Adventure", "Thriller"],
    backdropUrl: "/artwork/inception.svg",
  },
  {
    id: "176371",
    title: "Blade Runner 2049",
    year: 2017,
    genres: ["Sci-fi", "Drama", "Thriller"],
    backdropUrl: "/artwork/blade-runner.svg",
  },
  {
    id: "2571",
    title: "The Matrix",
    year: 1999,
    genres: ["Sci-fi", "Action", "Thriller"],
    backdropUrl: "/artwork/inception.svg",
  },
  {
    id: "68157",
    title: "Inglourious Basterds",
    year: 2009,
    genres: ["Drama", "War", "Thriller"],
  },
  {
    id: "318",
    title: "The Shawshank Redemption",
    year: 1994,
    genres: ["Drama", "Crime"],
  },
  {
    id: "296",
    title: "Pulp Fiction",
    year: 1994,
    genres: ["Crime", "Drama", "Thriller"],
  },
  {
    id: "58559",
    title: "The Dark Knight",
    year: 2008,
    genres: ["Action", "Crime", "Drama"],
    backdropUrl: "/artwork/inception.svg",
  },
  {
    id: "60069",
    title: "WALL·E",
    year: 2008,
    genres: ["Animation", "Adventure", "Sci-fi"],
    backdropUrl: "/artwork/interstellar.svg",
  },
  {
    id: "48780",
    title: "The Prestige",
    year: 2006,
    genres: ["Drama", "Mystery", "Thriller"],
  },
];

export const defaultMovie = movies[0];

export function mockRecommendations(
  input: RecommendationRequest,
): RecommendationResponse {
  const seedMovies = input.seedMovieIds.map((id) => {
    const movie = movies.find((item) => item.id === id);
    if (!movie) throw new Error("Movie not found");
    return movie;
  });
  const seedGenres = new Set(seedMovies.flatMap((movie) => movie.genres));
  const { genres, yearFrom, yearTo } = { genres: [], ...input.filters };
  const wanted = new Set(genres.map(formatGenre));
  const excluded = new Set([
    ...input.seedMovieIds,
    ...input.hiddenMovieIds,
    ...(input.excludeRated
      ? input.ratings.map((rating) => rating.movieId)
      : []),
  ]);
  const candidates = movies
    .filter(
      ({ id, year = 0, genres: own }) =>
        !excluded.has(id) &&
        (wanted.size === 0 || own.some((genre) => wanted.has(genre))) &&
        year >= (yearFrom ?? 0) &&
        year <= (yearTo ?? Infinity),
    )
    .map((movie) => ({
      movie,
      shared: movie.genres.filter((genre) => seedGenres.has(genre)),
    }))
    .filter((item) => item.shared.length > 0);
  candidates.sort((a, b) => b.shared.length - a.shared.length);
  return {
    seedMovies,
    requestedMethod: input.method,
    appliedMethod: "content_based",
    isDemo: true,
    fallbackReason:
      input.method !== "content_based"
        ? "This demo shows Similar style picks only. Best match and Fans also liked need the connected recommendation service."
        : null,
    items: candidates.slice(0, input.limit).map(({ movie, shared }, index) => ({
      movie,
      rank: index + 1,
      reasons: [
        `Same ${shared.length === 1 ? "genre" : "genres"}: ${shared.map(formatGenre).join(", ")}`,
      ],
    })),
  };
}

export const demoPreview = mockRecommendations({
  seedMovieIds: [defaultMovie.id],
  method: "hybrid",
  limit: 12,
  ratings: [],
  excludeRated: true,
  hiddenMovieIds: [],
});
