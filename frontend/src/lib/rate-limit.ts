type Bucket = { count: number; resetAt: number };

export function createRateLimiter({
  limit,
  windowMs,
  maxClients = 10_000,
}: {
  limit: number;
  windowMs: number;
  maxClients?: number;
}) {
  const buckets = new Map<string, Bucket>();

  return function check(client: string, now = Date.now()) {
    let bucket = buckets.get(client);
    if (!bucket || bucket.resetAt <= now) {
      if (buckets.size >= maxClients) {
        for (const [key, old] of buckets)
          if (old.resetAt <= now) buckets.delete(key);
        if (buckets.size >= maxClients)
          buckets.delete(buckets.keys().next().value!);
      }
      bucket = { count: 0, resetAt: now + windowMs };
      buckets.set(client, bucket);
    }
    bucket.count += 1;
    return {
      allowed: bucket.count <= limit,
      retryAfterSeconds: Math.max(1, Math.ceil((bucket.resetAt - now) / 1000)),
    };
  };
}

export function clientId(request: Request) {
  const forwarded = request.headers.get("x-forwarded-for");
  const first = forwarded?.split(",")[0]?.trim();
  return first || request.headers.get("x-real-ip") || "local";
}

export function tooManyRequests(retryAfterSeconds: number) {
  return Response.json(
    { error: "Too many requests. Please wait a moment and try again." },
    { status: 429, headers: { "Retry-After": String(retryAfterSeconds) } },
  );
}
