import { NextRequest, NextResponse } from "next/server";
import { COUNTRY_CODE, DEFAULT_COUNTRY } from "@/lib/country";
import { movieDetailsSchema, type MovieDetails } from "@/lib/types";
import { serviceRequest } from "@/lib/service";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";
import { createTtlCache } from "@/lib/ttl-cache";

const limiter = createRateLimiter({ limit: 60, windowMs: 60_000 });
const cache = createTtlCache<MovieDetails>({
  ttlMs: 10 * 60_000,
  maxEntries: 300,
});

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);
  if (!process.env.RECOMMENDATION_API_URL)
    return NextResponse.json(
      { error: "Film details need the connected service." },
      { status: 503 },
    );

  const { id } = await params;
  const country =
    request.nextUrl.searchParams.get("country") ?? DEFAULT_COUNTRY;
  if (id.length > 40 || !COUNTRY_CODE.test(country))
    return NextResponse.json({ error: "Invalid request." }, { status: 400 });
  try {
    const key = `${id}|${country}`;
    const cached = cache.get(key);
    if (cached) return NextResponse.json(cached);
    const result = movieDetailsSchema.parse(
      await serviceRequest(
        `movies/${encodeURIComponent(id)}/details?country=${country}`,
      ),
    );
    // A failed lookup is worth trying again, so only real answers are kept.
    if (result.watchStatus !== "unavailable") cache.set(key, result);
    return NextResponse.json(result);
  } catch {
    return NextResponse.json(
      { error: "Film details are unavailable." },
      { status: 502 },
    );
  }
}
