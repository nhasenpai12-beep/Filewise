import { z } from "zod";

export const methodSchema = z.enum([
  "hybrid",
  "content_based",
  "collaborative",
]);
// Only our own demo artwork or TMDB's image server may appear on the page.
const imageUrlSchema = z
  .string()
  .refine(
    (value) =>
      value.startsWith("/artwork/") ||
      value.startsWith("https://image.tmdb.org/t/p/"),
  )
  .nullable()
  .optional();
export const movieSchema = z.object({
  id: z.string().min(1),
  title: z.string().min(1),
  year: z.number().int().optional(),
  genres: z.array(z.string()).default([]),
  posterUrl: imageUrlSchema,
  backdropUrl: imageUrlSchema,
});
export const ratingSchema = z.object({
  movieId: z.string().min(1),
  rating: z.number().int().min(1).max(5),
});
export const MAX_SEEDS = 3;
export const filtersSchema = z.object({
  genres: z.array(z.string().max(40)).max(20).default([]),
  yearFrom: z.number().int().min(1870).max(2100).optional(),
  yearTo: z.number().int().min(1870).max(2100).optional(),
  maxRuntime: z.number().int().min(1).max(1000).optional(),
  country: z
    .string()
    .regex(/^[A-Z]{2}$/)
    .default("US"),
  services: z.array(z.string().max(100)).max(30).default([]),
});
export const requestSchema = z.object({
  seedMovieIds: z
    .array(z.string().min(1))
    .min(1)
    .max(MAX_SEEDS)
    .refine((ids) => new Set(ids).size === ids.length, "Duplicate movies"),
  method: methodSchema,
  limit: z.number().int().min(1).max(12).default(4),
  ratings: z
    .array(ratingSchema)
    .max(500)
    .refine(
      (items) =>
        new Set(items.map((item) => item.movieId)).size === items.length,
      "Duplicate ratings",
    ),
  excludeRated: z.boolean().default(true),
  filters: filtersSchema.optional(),
  hiddenMovieIds: z.array(z.string().min(1).max(40)).max(500).default([]),
});
export const responseSchema = z
  .object({
    seedMovies: z.array(movieSchema).min(1).max(MAX_SEEDS),
    requestedMethod: methodSchema,
    appliedMethod: methodSchema,
    fallbackReason: z.string().nullable().optional(),
    isDemo: z.boolean(),
    items: z
      .array(
        z.object({
          movie: movieSchema,
          rank: z.number().int().positive(),
          reasons: z.array(z.string()).min(1),
        }),
      )
      .max(12),
  })
  .superRefine((value, context) => {
    if (
      value.requestedMethod !== value.appliedMethod &&
      !value.fallbackReason
    ) {
      context.addIssue({
        code: "custom",
        message: "A changed method must explain its fallback",
      });
    }
  });
export const searchSchema = z.object({
  items: z.array(movieSchema),
  fuzzy: z.boolean().default(false), // only guesses at a misspelled title
});
export const servicesSchema = z.object({
  country: z.string(),
  countries: z.array(z.string()),
  checked: z.string().optional(),
  services: z.array(
    z.object({
      name: z.string().min(1),
      logoUrl: imageUrlSchema,
      films: z.number().int(),
    }),
  ),
});
export const savedSchema = z.object({
  ratings: z.array(
    z.object({ movie: movieSchema, rating: ratingSchema.shape.rating }),
  ),
  watchlist: z.array(movieSchema),
  hidden: z.array(movieSchema).default([]),
});
const watchProviderSchema = z.object({
  name: z.string().min(1),
  logoUrl: imageUrlSchema,
});
export const movieDetailsSchema = z.object({
  movie: movieSchema,
  overview: z.string().optional(),
  tagline: z.string().optional(),
  runtime: z.number().int().optional(),
  trailerKey: z
    .string()
    .regex(/^[\w-]{11}$/)
    .optional(),
  directors: z.array(z.string()),
  cast: z.array(
    z.object({
      name: z.string(),
      character: z.string().optional(),
      photoUrl: imageUrlSchema,
    }),
  ),
  average: z.number().optional(),
  ratingCount: z.number().int(),
  similar: z.array(movieSchema),
  country: z.string(),
  countries: z.array(z.string()),
  watchStatus: z.enum(["available", "none", "unavailable"]),
  watch: z
    .object({
      link: z.string().startsWith("https://www.themoviedb.org/").optional(),
      stream: z.array(watchProviderSchema),
      free: z.array(watchProviderSchema),
      rent: z.array(watchProviderSchema),
      buy: z.array(watchProviderSchema),
    })
    .optional(),
});
export type MovieDetails = z.infer<typeof movieDetailsSchema>;
export type WatchProvider = z.infer<typeof watchProviderSchema>;
export type Filters = z.infer<typeof filtersSchema>;
export type SearchResult = z.infer<typeof searchSchema>;
export type Services = z.infer<typeof servicesSchema>;
export type Saved = z.infer<typeof savedSchema>;
export type Movie = z.infer<typeof movieSchema>;
export type Method = z.infer<typeof methodSchema>;
export type Rating = z.infer<typeof ratingSchema>;
export type RecommendationRequest = z.infer<typeof requestSchema>;
export type RecommendationResponse = z.infer<typeof responseSchema>;
export const methodNames: Record<Method, string> = {
  hybrid: "Best match",
  content_based: "Similar style",
  collaborative: "Fans also liked",
};
export const methodDescriptions: Record<Method, string> = {
  hybrid: "Films that feel like this one and that its fans loved.",
  content_based: "Films closest in genre, mood and themes.",
  collaborative: "What people who loved this film also rated highly.",
};
