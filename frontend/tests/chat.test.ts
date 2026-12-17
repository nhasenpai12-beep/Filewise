import assert from "node:assert/strict";
import test from "node:test";
import {
  chatRequestSchema,
  citedIds,
  readChatEvents,
  splitCitations,
} from "../src/lib/chat";

test("citations split into text and movie parts", () => {
  assert.deepEqual(splitCitations("Try [[movie:2571]] or [[movie:1]]!"), [
    { kind: "text", text: "Try " },
    { kind: "movie", id: "2571" },
    { kind: "text", text: " or " },
    { kind: "movie", id: "1" },
    { kind: "text", text: "!" },
  ]);
  assert.deepEqual(citedIds("[[movie:5]] and [[movie:5]] and [[movie:7]]"), [
    "5",
    "7",
  ]);
});

test("a half-streamed citation is held back until complete", () => {
  assert.deepEqual(splitCitations("Try [[movie:25"), [
    { kind: "text", text: "Try " },
  ]);
  assert.deepEqual(splitCitations("Try [[movie:2571]"), [
    { kind: "text", text: "Try " },
  ]);
});

test("malformed citations stay plain text", () => {
  assert.deepEqual(splitCitations("[[movie:<script>]]"), [
    { kind: "text", text: "[[movie:<script>]]" },
  ]);
});

test("event stream reader handles split chunks and skips bad events", async () => {
  const encoder = new TextEncoder();
  const chunks = [
    'data: {"type":"text","te',
    'xt":"Hi"}\n\ndata: not json\n\n',
    'data: {"type":"oops"}\n\ndata: {"type":"done"}\n\n',
  ];
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  const events = [];
  for await (const event of readChatEvents(body)) events.push(event);
  assert.deepEqual(events, [{ type: "text", text: "Hi" }, { type: "done" }]);
});

test("chat requests must end with a short user message", () => {
  const ok = { messages: [{ role: "user", content: "hi" }], ratings: [] };
  assert.equal(chatRequestSchema.safeParse(ok).success, true);
  assert.equal(
    chatRequestSchema.safeParse({
      ...ok,
      messages: [{ role: "user", content: "x".repeat(1001) }],
    }).success,
    false,
  );
  assert.equal(
    chatRequestSchema.safeParse({
      ...ok,
      messages: [
        { role: "user", content: "hi" },
        { role: "assistant", content: "hello" },
      ],
    }).success,
    false,
  );
});
