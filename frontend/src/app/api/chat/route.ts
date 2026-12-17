import { NextRequest, NextResponse } from "next/server";
import { chatRequestSchema } from "@/lib/chat";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";
import { serviceStream } from "@/lib/service";

// Each chat turn calls a paid model, so this limit is stricter than search.
const limiter = createRateLimiter({ limit: 10, windowMs: 60_000 });

export async function POST(request: NextRequest) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);

  if (!process.env.RECOMMENDATION_API_URL)
    return NextResponse.json(
      { error: "Chat needs the connected recommendation service." },
      { status: 503 },
    );

  const parsed = chatRequestSchema.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success)
    return NextResponse.json(
      { error: "Invalid chat request." },
      { status: 400 },
    );

  try {
    const stream = await serviceStream(
      "chat",
      parsed.data,
      AbortSignal.any([request.signal, AbortSignal.timeout(120_000)]),
    );
    return new Response(stream, {
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return NextResponse.json(
      { error: "Chat is unavailable. Please try again." },
      { status: 502 },
    );
  }
}
