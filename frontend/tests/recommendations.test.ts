import assert from "node:assert/strict";
import test from "node:test";
import { demoPreview, movies, mockRecommendations } from "../src/lib/mock-data";
import {
  requestSchema,
  movieSchema,
  responseSchema,
  type RecommendationRequest,
} from "../src/lib/types";
import { clearedFilters, describeFilters, noFilters } from "../src/lib/filters";
import { formatTitles } from "../src/lib/format";
import { validateRecommendations } from "../src/lib/recommendations";

const input: RecommendationRequest = {
  seedMovieIds: ["109487"],
  method: "hybrid",
  limit: 4,
  ratings: [],
  excludeRated: true,
  hiddenMovieIds: [],
};

test("demo matches the contract, keeps the example order and reports its fallback", () => {
  const response = responseSchema.parse(mockRecommendations(input));
  assert.deepEqual(
    response.items.map((item) => item.movie.title),
    ["The Martian", "Arrival", "Inception", "Blade Runner 2049"],
  );
  assert.equal(response.isDemo, true);
  assert.equal(response.appliedMethod, "content_based");
  assert.ok(response.fallbackReason);
});

test("rated movies and the seed are excluded on the server, including when all films are rated", () => {
  const result = mockRecommendations({
    ...input,
    ratings: [{ movieId: "134130", rating: 5 }],
  });
  assert.ok(
    result.items.every(
      (item) => !["134130", ...input.seedMovieIds].includes(item.movie.id),
    ),
  );
  assert.equal(
    mockRecommendations({
      ...input,
      ratings: movies.map((movie) => ({ movieId: movie.id, rating: 3 })),
    }).items.length,
    0,
  );
});

test("films marked not interested are excluded", () => {
  const items = mockRecommendations({
    ...input,
    hiddenMovieIds: ["134130"],
  }).items;
  assert.equal(items.length, 4);
  assert.ok(items.every((item) => item.movie.id !== "134130"));
});

test("invalid ratings and duplicate IDs are rejected", () => {
  assert.equal(
    requestSchema.safeParse({
      ...input,
      ratings: [{ movieId: "318", rating: 6 }],
    }).success,
    false,
  );
  assert.equal(
    requestSchema.safeParse({
      ...input,
      ratings: [{ movieId: "318", rating: 1.5 }],
    }).success,
    false,
  );
  assert.equal(
    requestSchema.safeParse({
      ...input,
      ratings: [
        { movieId: "318", rating: 2 },
        { movieId: "318", rating: 5 },
      ],
    }).success,
    false,
  );
});

test("response validation rejects malformed, mismatched and unexplained fallback responses", () => {
  assert.throws(() => validateRecommendations({ items: [] }, input));
  assert.throws(() =>
    validateRecommendations({ ...demoPreview, seedMovies: [movies[1]] }, input),
  );
  assert.throws(() =>
    validateRecommendations({ ...demoPreview, fallbackReason: null }, input),
  );
});

test("defensive normalization preserves backend order and excludes duplicates and rated films", () => {
  const result = validateRecommendations(
    {
      ...demoPreview,
      items: [
        demoPreview.items[1],
        demoPreview.items[0],
        demoPreview.items[1],
        demoPreview.items[2],
      ],
    },
    { ...input, ratings: [{ movieId: "134130", rating: 5 }] },
  );
  assert.deepEqual(
    result.items.map((item) => [item.movie.title, item.rank]),
    [
      ["Arrival", 1],
      ["Inception", 2],
    ],
  );
});

test("only demo artwork and TMDB images are accepted", () => {
  const movie = { id: "1", title: "Film", genres: [] };
  assert.equal(
    movieSchema.safeParse({
      ...movie,
      posterUrl: "https://image.tmdb.org/t/p/w342/a.jpg",
      backdropUrl: "/artwork/arrival.svg",
    }).success,
    true,
  );
  for (const url of [
    "https://evil.example/a.jpg",
    "http://image.tmdb.org/t/p/w342/a.jpg",
    "javascript:alert(1)",
  ])
    assert.equal(
      movieSchema.safeParse({ ...movie, posterUrl: url }).success,
      false,
    );
});

test("up to three different films can be chosen", () => {
  const choose = (...seedMovieIds: string[]) =>
    requestSchema.safeParse({ ...input, seedMovieIds }).success;
  assert.ok(choose("1", "2", "3"));
  for (const bad of [[], ["1", "1"], ["1", "2", "3", "4"]])
    assert.equal(choose(...bad), false);
  const result = mockRecommendations({
    ...input,
    seedMovieIds: ["109487", "318"],
  });
  assert.equal(
    formatTitles(result.seedMovies.map((m) => m.title)),
    "Interstellar and The Shawshank Redemption",
  );
  assert.ok(
    result.items.every((item) => !["109487", "318"].includes(item.movie.id)),
  );
});

test("filters narrow the demo and describe themselves", () => {
  const filters = {
    ...noFilters("GB"),
    genres: ["Sci-Fi"],
    yearFrom: 2010,
    yearTo: 2019,
  };
  const { items } = mockRecommendations({ ...input, limit: 12, filters });
  assert.ok(items.length > 0);
  assert.ok(
    items.every(
      ({ movie }) => movie.genres.includes("Sci-fi") && movie.year! >= 2010,
    ),
  );
  assert.deepEqual(describeFilters(filters), ["Sci-fi", "2010s"]);
  assert.deepEqual(
    describeFilters({
      ...noFilters("GB"),
      yearTo: 1999,
      maxRuntime: 90,
      services: ["Netflix", "Max"],
    }),
    ["1990s or earlier", "Up to 1h 30m", "On Netflix or Max"],
  );
  assert.deepEqual(describeFilters(clearedFilters(filters)), []);
  assert.equal(clearedFilters(filters).country, "GB");
});
