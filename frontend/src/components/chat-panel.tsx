"use client";

import { useEffect, useId, useRef, useState, type CSSProperties } from "react";
import { ArrowUp, MessageCircle, Square, X } from "lucide-react";
import {
  MAX_CHAT_MESSAGE,
  citedIds,
  readChatEvents,
  splitCitations,
  type ChatMessage,
} from "@/lib/chat";
import { formatTitle } from "@/lib/format";
import type { Movie, Rating } from "@/lib/types";
import {
  MovieActions,
  MovieMeta,
  type MovieActionHandlers,
} from "./movie-actions";
import { PosterButton } from "./poster-button";

type Turn = ChatMessage & {
  error?: string;
  notice?: string;
  pending?: boolean;
  activity?: string; // what the assistant is doing while no text arrives
};

const TYPE_RATE = 75; // characters per second: a calm reading pace
const CATCH_UP_SECONDS = 0.8; // a long backlog is typed out in about this long

const SUGGESTIONS = [
  "Something like Interstellar but less sad",
  "A funny heist movie for tonight",
  "Mind-bending films from after 2010",
  "What should I watch based on my ratings?",
];
const HISTORY_LIMIT = 20;

export function ChatPanel({
  open,
  onOpenChange: setOpen,
  ratings,
  hiddenMovieIds,
  actions,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  ratings: Rating[];
  hiddenMovieIds: string[];
  actions: MovieActionHandlers;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [movies, setMovies] = useState<Map<string, Movie>>(new Map());
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const controller = useRef<AbortController | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const followLog = useRef(true); // keep scrolled to the newest text
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);
  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [turns.length]);
  useEffect(() => {
    // Text types out between state updates, so follow the content's height.
    const log = logRef.current;
    const content = contentRef.current;
    if (!open || !log || !content) return;
    const observer = new ResizeObserver(() => {
      if (followLog.current) log.scrollTo({ top: log.scrollHeight });
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, [open]);
  useEffect(() => () => controller.current?.abort(), []);

  function updateLast(change: (turn: Turn) => Turn) {
    setTurns((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
  }

  async function send(text: string) {
    const content = text.trim().slice(0, MAX_CHAT_MESSAGE);
    if (!content || busy) return;
    const history: ChatMessage[] = [
      ...turns
        .filter((turn) => !turn.error && turn.content)
        .map(({ role, content }) => ({ role, content })),
      { role: "user" as const, content },
    ].slice(-HISTORY_LIMIT);
    while (history[0]?.role !== "user") history.shift();

    setTurns((all) => [
      ...all,
      { role: "user", content },
      { role: "assistant", content: "", pending: true, activity: "Thinking" },
    ]);
    followLog.current = true;
    setDraft("");
    setBusy(true);
    setStatus("Searching the catalog…");
    controller.current = new AbortController();

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: history, ratings, hiddenMovieIds }),
        signal: controller.current.signal,
      });
      if (!response.ok || !response.body) {
        const body = await response.json().catch(() => null);
        throw new Error(
          response.status === 429
            ? "You’re sending messages quickly. Wait a moment and try again."
            : (body?.error ?? "Chat is unavailable right now."),
        );
      }
      for await (const event of readChatEvents(response.body)) {
        if (event.type === "text")
          updateLast((turn) => ({
            ...turn,
            content: turn.content + event.text,
            activity: undefined,
          }));
        else if (event.type === "status") {
          updateLast((turn) => ({ ...turn, activity: event.message }));
          setStatus(`${event.message}…`);
        } else if (event.type === "movies")
          setMovies((known) => {
            const next = new Map(known);
            for (const movie of event.movies) next.set(movie.id, movie);
            return next;
          });
        else if (event.type === "error")
          updateLast((turn) => ({ ...turn, error: event.message }));
        else if (event.type === "notice")
          updateLast((turn) => ({ ...turn, notice: event.message }));
      }
      setStatus("Answer ready.");
    } catch (error) {
      if (controller.current?.signal.aborted) {
        updateLast((turn) => ({
          ...turn,
          error: turn.content ? undefined : "Stopped.",
        }));
        setStatus("Stopped.");
      } else {
        const message =
          error instanceof Error ? error.message : "Chat is unavailable.";
        updateLast((turn) => ({ ...turn, error: message }));
        setStatus(message);
      }
    } finally {
      updateLast((turn) => ({ ...turn, pending: false }));
      setBusy(false);
      controller.current = null;
    }
  }

  if (!open)
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="btn btn--float fixed inset-x-0 bottom-0 z-[300] min-h-14 sm:inset-x-auto sm:right-6 sm:bottom-6 sm:min-h-12"
      >
        <MessageCircle size={18} strokeWidth={1.5} aria-hidden="true" />
        Ask Framewise
      </button>
    );

  return (
    <section
      role="dialog"
      aria-labelledby={titleId}
      className="fixed inset-0 z-[400] flex flex-col bg-paper sm:inset-auto sm:right-6 sm:bottom-6 sm:h-[min(680px,calc(100dvh-48px))] sm:w-[440px] sm:border sm:border-field-edge"
      onKeyDown={(event) => {
        if (event.key === "Escape") setOpen(false);
      }}
    >
      <header className="flex items-center gap-3 border-b border-rule py-3 pr-2 pl-5">
        <MessageCircle
          size={20}
          strokeWidth={1.5}
          className="text-accent"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1">
          <h2 id={titleId} className="caps caps-400 max-w-none text-title">
            Ask Framewise
          </h2>
          <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-muted">
            <span>Searches our catalog of 17,000 films</span>
            <span>Can make mistakes</span>
          </p>
        </div>
        <button
          type="button"
          aria-label="Close chat"
          onClick={() => setOpen(false)}
          className="btn btn--icon"
        >
          <X size={20} strokeWidth={1.5} aria-hidden="true" />
        </button>
      </header>

      <div
        ref={logRef}
        role="log"
        aria-label="Conversation"
        className="flex-1 overflow-y-auto px-5 py-6"
        onScroll={(event) => {
          const log = event.currentTarget;
          followLog.current =
            log.scrollHeight - log.scrollTop - log.clientHeight < 48;
        }}
      >
        <div ref={contentRef} className="space-y-6">
          {turns.length === 0 && (
            <div>
              <p className="text-ink-2">
                Describe what you’re in the mood for, or ask about a film. I’ll
                search the catalog and use your ratings.
              </p>
              <ul className="mt-5 border-t border-rule">
                {SUGGESTIONS.map((suggestion) => (
                  <li key={suggestion}>
                    <button
                      type="button"
                      onClick={() => void send(suggestion)}
                      className="flex min-h-12 w-full items-center border-b border-rule px-1 text-left transition-colors hover:bg-paper-2 hover:text-ink active:translate-y-px"
                    >
                      {suggestion}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {turns.map((turn, index) =>
            turn.role === "user" ? (
              <p
                key={index}
                className="ml-auto w-fit max-w-[85%] bg-paper-3 px-4 py-2.5 whitespace-pre-wrap"
              >
                {turn.content}
              </p>
            ) : (
              <AssistantTurn
                key={index}
                turn={turn}
                movies={movies}
                actions={actions}
              />
            ),
          )}
        </div>
      </div>
      <p role="status" className="sr-only">
        {status}
      </p>

      <form
        className="flex items-end gap-2 border-t border-rule p-3"
        onSubmit={(event) => {
          event.preventDefault();
          void send(draft);
        }}
      >
        <label htmlFor={`${titleId}-input`} className="sr-only">
          Message
        </label>
        <textarea
          id={`${titleId}-input`}
          ref={inputRef}
          rows={1}
          value={draft}
          maxLength={MAX_CHAT_MESSAGE}
          placeholder="e.g. a cosy mystery under 2 hours"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void send(draft);
            }
          }}
          className="field max-h-32 flex-1 resize-none px-4 py-3 leading-snug"
        />
        {busy ? (
          <button
            type="button"
            aria-label="Stop answer"
            onClick={() => controller.current?.abort()}
            className="btn btn--quiet w-12 shrink-0 px-0"
          >
            <Square size={14} className="fill-current" aria-hidden="true" />
          </button>
        ) : (
          <button
            type="submit"
            aria-label="Send message"
            disabled={!draft.trim()}
            className="btn btn--primary w-12 shrink-0 px-0"
          >
            <ArrowUp size={20} strokeWidth={1.5} aria-hidden="true" />
          </button>
        )}
      </form>
    </section>
  );
}

function AssistantTurn({
  turn,
  movies,
  actions,
}: {
  turn: Turn;
  movies: Map<string, Movie>;
  actions: MovieActionHandlers;
}) {
  const shown = useTypedLength(turn.content, Boolean(turn.pending));
  const typing = shown < turn.content.length;
  const settled = !turn.pending && !typing;
  // Only films a tool actually returned become cards; anything else stays plain text.
  const cited = citedIds(turn.content)
    .map((id) => movies.get(id))
    .filter((movie): movie is Movie => Boolean(movie));
  return (
    <div className="space-y-3" aria-busy={!settled}>
      {turn.content && (
        <p className="whitespace-pre-wrap">
          {splitCitations(turn.content.slice(0, shown)).map((part, index) =>
            part.kind === "text" ? (
              part.text
            ) : movies.has(part.id) ? (
              <strong
                key={index}
                className="font-normal text-ink underline decoration-rule underline-offset-4"
              >
                {formatTitle(movies.get(part.id)!.title)}
              </strong>
            ) : (
              <span key={index} className="text-muted">
                (unknown film)
              </span>
            ),
          )}
          {!settled && <span aria-hidden="true" className="typing-cursor" />}
        </p>
      )}
      {turn.pending && turn.activity && !typing && (
        <p className="flex items-center gap-2.5 text-sm text-muted">
          <span aria-hidden="true" className="flex gap-1">
            {[0, 1, 2].map((dot) => (
              <span
                key={dot}
                className="size-1.5 animate-pulse bg-accent"
                style={{ animationDelay: `${dot * 180}ms` }}
              />
            ))}
          </span>
          {turn.activity}…
        </p>
      )}
      {turn.error && !typing && <p className="text-error">{turn.error}</p>}
      {turn.notice && settled && (
        <p className="reveal text-sm text-muted">{turn.notice}</p>
      )}
      {settled && cited.length > 0 && (
        <ul className="border-t border-rule" aria-label="Films in this answer">
          {cited.map((movie, index) => (
            <li
              key={movie.id}
              className="reveal flex gap-4 border-b border-rule py-3"
              style={{ "--reveal-order": index } as CSSProperties}
            >
              <PosterButton
                movie={movie}
                onOpen={actions.onOpenDetails}
                className="w-16 shrink-0 self-start"
              />
              <div className="min-w-0">
                <p className="caps caps-400 text-xl">
                  {formatTitle(movie.title)}
                </p>
                <MovieMeta movie={movie} className="mt-1 text-sm text-muted" />
                <div className="mt-2">
                  <MovieActions movie={movie} {...actions} />
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** How much of `text` to show: it types out at a reading pace, and speeds up
 *  when a lot arrives at once, so a reply never lands as one instant block.
 *  Turns that were already complete when shown appear whole. */
function useTypedLength(text: string, live: boolean): number {
  const [shown, setShown] = useState(() => (live ? 0 : text.length));
  const shownRef = useRef(shown);

  useEffect(() => {
    const instant = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    let frame = 0;
    let last = performance.now();
    let carry = 0;
    const tick = (now: number) => {
      const backlog = text.length - shownRef.current;
      if (backlog <= 0) return;
      const seconds = Math.min((now - last) / 1000, 0.1);
      last = now;
      carry += instant
        ? backlog
        : Math.max(TYPE_RATE, backlog / CATCH_UP_SECONDS) * seconds;
      let next = Math.min(text.length, shownRef.current + Math.floor(carry));
      carry -= Math.floor(carry);
      const code = text.charCodeAt(next - 1);
      if (code >= 0xd800 && code <= 0xdbff) next += 1; // don't split an emoji
      if (next !== shownRef.current) {
        shownRef.current = next;
        setShown(next);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [text]);

  return Math.min(shown, text.length);
}
