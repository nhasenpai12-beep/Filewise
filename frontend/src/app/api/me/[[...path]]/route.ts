import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { callService, ServiceError } from "@/lib/service";
import { clientId, createRateLimiter, tooManyRequests } from "@/lib/rate-limit";

// A visitor's ratings, watchlist and hidden films. There are no accounts: the browser holds a
// random id in a cookie scripts can't read, made the first time they save something.
const COOKIE = "framewise_visitor";
const VISITOR = /^[A-Za-z0-9_-]{43}$/;
const YEAR = 365 * 24 * 60 * 60;
const MAX_BODY = 50_000;
const ALLOWED: [method: string, path: RegExp][] = [
  ["GET", /^$/],
  ["DELETE", /^$/],
  ["POST", /^ratings$/],
  ["PUT", /^(ratings|watchlist|hidden)\/[\w-]{1,40}$/],
  ["DELETE", /^(ratings|watchlist|hidden)\/[\w-]{1,40}$/],
];
const limiter = createRateLimiter({ limit: 120, windowMs: 60_000 });

async function handle(
  request: NextRequest,
  { params }: { params: Promise<{ path?: string[] }> },
) {
  const { allowed, retryAfterSeconds } = limiter(clientId(request));
  if (!allowed) return tooManyRequests(retryAfterSeconds);
  const { method } = request;
  const path = ((await params).path ?? []).join("/");
  const fail = (error: string, status: number) =>
    NextResponse.json({ error }, { status });
  if (!ALLOWED.some(([verb, shape]) => verb === method && shape.test(path)))
    return fail("Not found.", 404);
  // Otherwise another website could swap this visitor's cookie for a new one.
  const site = request.headers.get("sec-fetch-site");
  if (method !== "GET" && site && site !== "same-origin")
    return fail("Not allowed.", 403);
  if (!process.env.RECOMMENDATION_API_URL)
    return fail("Saving needs the connected service.", 503);

  const cookie = request.cookies.get(COOKIE)?.value;
  const known = cookie && VISITOR.test(cookie) ? cookie : null;
  const adds = method === "PUT" || method === "POST";
  if (!known && method === "GET")
    return NextResponse.json({ ratings: [], watchlist: [], hidden: [] });
  if (!known && !adds) return new NextResponse(null, { status: 204 });
  const visitor = known ?? randomBytes(32).toString("base64url");
  const body = adds ? await request.text() : undefined;
  if (body && body.length > MAX_BODY) return fail("Too much data.", 413);

  try {
    const answer = await callService(path ? `me/${path}` : "me", {
      method,
      body: body || undefined,
      headers: { "X-Visitor": visitor },
      signal: AbortSignal.timeout(15_000),
    });
    const response =
      answer.status === 204
        ? new NextResponse(null, { status: 204 })
        : NextResponse.json(await answer.json());
    response.headers.set("Cache-Control", "no-store");
    if (method === "DELETE" && !path) response.cookies.delete(COOKIE);
    else if (adds)
      response.cookies.set(COOKIE, visitor, {
        httpOnly: true,
        sameSite: "lax",
        secure:
          (request.headers.get("x-forwarded-proto") ??
            request.nextUrl.protocol.replace(":", "")) === "https",
        path: "/",
        maxAge: YEAR,
      });
    return response;
  } catch (error) {
    const status = error instanceof ServiceError ? error.status : 502;
    return [404, 409, 422].includes(status)
      ? fail("That couldn’t be saved.", status)
      : fail("Saved films are unavailable.", 502);
  }
}

export { handle as GET, handle as POST, handle as PUT, handle as DELETE };
