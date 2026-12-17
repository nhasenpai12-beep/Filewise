import { NextRequest, NextResponse } from "next/server";
import { COUNTRY_CODE, DEFAULT_COUNTRY } from "@/lib/country";
import { servicesSchema } from "@/lib/types";
import { serviceRequest } from "@/lib/service";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";

const limiter = createRateLimiter({ limit: 60, windowMs: 60_000 });

/** The streaming services we have listings for in one country. */
export async function GET(request: NextRequest) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);
  const country =
    request.nextUrl.searchParams.get("country") ?? DEFAULT_COUNTRY;
  if (!COUNTRY_CODE.test(country))
    return NextResponse.json({ error: "Invalid country." }, { status: 400 });
  try {
    return NextResponse.json(
      servicesSchema.parse(await serviceRequest(`services?country=${country}`)),
    );
  } catch {
    return NextResponse.json(
      { error: "Streaming services are unavailable." },
      { status: 502 },
    );
  }
}
