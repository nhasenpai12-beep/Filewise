import { NextRequest, NextResponse } from "next/server";
import { movies } from "@/lib/mock-data";
import { searchSchema, type SearchResult } from "@/lib/types";
import { serviceRequest } from "@/lib/service";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";
import { createTtlCache } from "@/lib/ttl-cache";

const limiter = createRateLimiter({ limit: 60, windowMs: 60_000 });
const cache = createTtlCache<SearchResult>({
  ttlMs: 60_000,
  maxEntries: 500,
});

export async function GET(request: NextRequest) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);

  const q = (request.nextUrl.searchParams.get("q") ?? "").trim().slice(0, 200);
  const rawLimit = Number(request.nextUrl.searchParams.get("limit") ?? 10);
  const limit = Number.isInteger(rawLimit)
    ? Math.max(1, Math.min(20, rawLimit))
    : 10;
  try {
    if (process.env.RECOMMENDATION_API_URL) {
      const key = `${q.toLowerCase()}|${limit}`;
      const cached = cache.get(key);
      if (cached) return NextResponse.json(cached);
      const result = searchSchema.parse(
        await serviceRequest(
          `movies?q=${encodeURIComponent(q)}&limit=${limit}`,
        ),
      );
      cache.set(key, result);
      return NextResponse.json(result);
    }
    return NextResponse.json({
      items: movies
        .filter((movie) =>
          `${movie.title} ${movie.year}`
            .toLowerCase()
            .includes(q.toLowerCase()),
        )
        .slice(0, limit),
    });
  } catch {
    return NextResponse.json(
      { error: "Movie search is unavailable." },
      { status: 502 },
    );
  }
}
