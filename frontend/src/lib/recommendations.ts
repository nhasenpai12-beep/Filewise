import {
  responseSchema,
  searchSchema,
  type RecommendationRequest,
  type RecommendationResponse,
} from "./types";

export function validateRecommendations(
  data: unknown,
  input: RecommendationRequest,
): RecommendationResponse {
  const result = responseSchema.parse(data);
  if (
    result.seedMovies.map((movie) => movie.id).join() !==
      input.seedMovieIds.join() ||
    result.requestedMethod !== input.method
  )
    throw new Error("Mismatched recommendation response");
  const excluded = new Set([
    ...input.seedMovieIds,
    ...input.hiddenMovieIds,
    ...(input.excludeRated
      ? input.ratings.map((rating) => rating.movieId)
      : []),
  ]);
  const seen = new Set<string>();
  return {
    ...result,
    items: result.items
      .filter(({ movie }) => {
        if (excluded.has(movie.id) || seen.has(movie.id)) return false;
        seen.add(movie.id);
        return true;
      })
      .slice(0, input.limit)
      .map((item, index) => ({ ...item, rank: index + 1 })),
  };
}

export async function getRecommendations(
  input: RecommendationRequest,
  signal: AbortSignal,
) {
  const response = await fetch("/api/recommendations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });
  if (!response.ok) throw new Error("Recommendation request failed");
  return validateRecommendations(await response.json(), input);
}

export async function searchMovies(query: string, signal: AbortSignal) {
  const response = await fetch(
    `/api/movies?q=${encodeURIComponent(query)}&limit=10`,
    { signal },
  );
  if (!response.ok) throw new Error("Movie search failed");
  return searchSchema.parse(await response.json());
}
