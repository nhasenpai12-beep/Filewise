import assert from "node:assert/strict";
import test from "node:test";
import {
  clientId,
  createRateLimiter,
  tooManyRequests,
} from "../src/lib/rate-limit";
import { createTtlCache } from "../src/lib/ttl-cache";

test("rate limiter blocks after the limit and resets after the window", () => {
  const check = createRateLimiter({ limit: 2, windowMs: 1000 });
  assert.equal(check("a", 0).allowed, true);
  assert.equal(check("a", 10).allowed, true);
  const blocked = check("a", 20);
  assert.equal(blocked.allowed, false);
  assert.equal(blocked.retryAfterSeconds, 1);
  assert.equal(check("b", 20).allowed, true, "clients are counted separately");
  assert.equal(check("a", 1000).allowed, true, "window resets");
});

test("rate limiter memory stays bounded", () => {
  const check = createRateLimiter({ limit: 1, windowMs: 1000, maxClients: 2 });
  check("a", 0);
  check("b", 0);
  check("c", 0);
  assert.equal(check("a", 0).allowed, true, "oldest client was evicted");
});

test("client id uses the first forwarded address", () => {
  const request = new Request("http://x", {
    headers: { "x-forwarded-for": "1.2.3.4, 10.0.0.1" },
  });
  assert.equal(clientId(request), "1.2.3.4");
  assert.equal(clientId(new Request("http://x")), "local");
});

test("429 response includes Retry-After", () => {
  const response = tooManyRequests(30);
  assert.equal(response.status, 429);
  assert.equal(response.headers.get("Retry-After"), "30");
});

test("cache returns fresh values, expires old ones and stays bounded", () => {
  const cache = createTtlCache<number>({ ttlMs: 100, maxEntries: 2 });
  cache.set("a", 1, 0);
  assert.equal(cache.get("a", 50), 1);
  assert.equal(cache.get("a", 100), undefined);
  cache.set("a", 1, 0);
  cache.set("b", 2, 0);
  cache.set("c", 3, 0);
  assert.equal(cache.get("a", 0), undefined);
  assert.equal(cache.get("c", 0), 3);
});
