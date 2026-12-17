import { z } from "zod";
import { movieSchema, ratingSchema } from "./types";

export const MAX_CHAT_MESSAGE = 1000;

export const chatMessageSchema = z.object({
  role: z.enum(["user", "assistant"]),
  content: z.string().min(1).max(8000),
});
export const chatRequestSchema = z
  .object({
    messages: z.array(chatMessageSchema).min(1).max(30),
    ratings: z.array(ratingSchema).max(500),
    hiddenMovieIds: z.array(z.string().min(1).max(40)).max(500).default([]),
  })
  .refine(
    ({ messages }) =>
      messages[0].role === "user" &&
      messages[messages.length - 1].role === "user" &&
      messages[messages.length - 1].content.length <= MAX_CHAT_MESSAGE,
    "Conversation must start and end with a short user message",
  );
export type ChatMessage = z.infer<typeof chatMessageSchema>;

export const chatEventSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("text"), text: z.string() }),
  z.object({ type: z.literal("movies"), movies: z.array(movieSchema) }),
  z.object({ type: z.literal("error"), message: z.string() }),
  z.object({ type: z.literal("notice"), message: z.string() }),
  // What the assistant is doing right now, e.g. "Searching 12,191 films for …".
  z.object({ type: z.literal("status"), message: z.string().max(200) }),
  z.object({ type: z.literal("done") }),
]);
export type ChatEvent = z.infer<typeof chatEventSchema>;

/** Reads a server-sent event stream of chat events, skipping anything malformed. */
export async function* readChatEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let end = buffer.indexOf("\n\n");
    while (end >= 0) {
      const chunk = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      end = buffer.indexOf("\n\n");
      if (!chunk.startsWith("data: ")) continue;
      try {
        const parsed = chatEventSchema.safeParse(JSON.parse(chunk.slice(6)));
        if (parsed.success) yield parsed.data;
      } catch {
        /* ignore a malformed event */
      }
    }
  }
}

export type ChatPart =
  { kind: "text"; text: string } | { kind: "movie"; id: string };

const CITATION = /\[\[movie:([A-Za-z0-9_-]{1,20})\]\]/g;

/** Splits "Try [[movie:2571]]!" into text and movie parts. A half-streamed
 *  citation at the very end ("Try [[mov") is held back until it completes. */
export function splitCitations(text: string): ChatPart[] {
  const complete = text.replace(/\[\[[^\]]*\]?$/, "");
  const parts: ChatPart[] = [];
  let last = 0;
  for (const match of complete.matchAll(CITATION)) {
    if (match.index > last)
      parts.push({ kind: "text", text: complete.slice(last, match.index) });
    parts.push({ kind: "movie", id: match[1] });
    last = match.index + match[0].length;
  }
  if (last < complete.length)
    parts.push({ kind: "text", text: complete.slice(last) });
  return parts;
}

export function citedIds(text: string): string[] {
  return [...new Set([...text.matchAll(CITATION)].map((match) => match[1]))];
}
