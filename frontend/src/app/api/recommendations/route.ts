import { NextRequest, NextResponse } from "next/server";
import { requestSchema } from "@/lib/types";
import { mockRecommendations, movies } from "@/lib/mock-data";
import { validateRecommendations } from "@/lib/recommendations";
import { serviceRequest } from "@/lib/service";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";

const limiter = createRateLimiter({ limit: 20, windowMs: 60_000 });

export async function POST(request: NextRequest) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);

  const parsed = requestSchema.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success)
    return NextResponse.json(
      { error: "Invalid recommendation request." },
      { status: 400 },
    );
  const input = parsed.data;
  try {
    if (process.env.RECOMMENDATION_API_URL) {
      const data = await serviceRequest("recommendations", {
        method: "POST",
        body: JSON.stringify(input),
      });
      const result = validateRecommendations(data, input);
      return NextResponse.json(result);
    }
    if (!input.seedMovieIds.every((id) => movies.some((m) => m.id === id)))
      return NextResponse.json({ error: "Movie not found." }, { status: 404 });
    return NextResponse.json(mockRecommendations(input));
  } catch {
    return NextResponse.json(
      { error: "Recommendations are unavailable. Please try again." },
      { status: 502 },
    );
  }
}
