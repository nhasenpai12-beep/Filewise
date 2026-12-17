import "server-only";

export class ServiceError extends Error {
  constructor(public status: number) {
    super("Upstream service failed");
  }
}

export async function callService(
  path: string,
  init: Omit<RequestInit, "headers"> & {
    signal: AbortSignal;
    headers?: Record<string, string>;
  },
) {
  const base = process.env.RECOMMENDATION_API_URL;
  if (!base) throw new Error("Service is not configured");
  const token = process.env.RECOMMENDATION_API_TOKEN;
  const response = await fetch(`${base.replace(/\/$/, "")}/${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...init.headers,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (!response.ok) throw new ServiceError(response.status);
  return response;
}

export async function serviceRequest(
  path: string,
  init?: { method?: string; body?: string },
) {
  const response = await callService(path, {
    ...init,
    signal: AbortSignal.timeout(15000),
  });
  return response.json();
}

// For the chat: hands back the upstream event stream untouched.
export async function serviceStream(
  path: string,
  body: unknown,
  signal: AbortSignal,
) {
  const response = await callService(path, {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
  if (!response.body) throw new Error("Upstream service sent no stream");
  return response.body;
}
