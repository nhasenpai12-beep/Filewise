export function createTtlCache<T>({
  ttlMs,
  maxEntries,
}: {
  ttlMs: number;
  maxEntries: number;
}) {
  const entries = new Map<string, { value: T; expiresAt: number }>();

  return {
    get(key: string, now = Date.now()) {
      const entry = entries.get(key);
      if (!entry) return undefined;
      if (entry.expiresAt <= now) {
        entries.delete(key);
        return undefined;
      }
      return entry.value;
    },
    set(key: string, value: T, now = Date.now()) {
      entries.delete(key);
      if (entries.size >= maxEntries)
        entries.delete(entries.keys().next().value!);
      entries.set(key, { value, expiresAt: now + ttlMs });
    },
  };
}
