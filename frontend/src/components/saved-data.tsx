import { useState } from "react";
import { formatTitle } from "@/lib/format";
import type { Movie } from "@/lib/types";

/** What is kept about the visitor, and the button that removes it. */
export function SavedData({
  isDemo,
  hasData,
  hidden,
  disabled,
  onRestore,
  onForget,
}: {
  isDemo: boolean;
  hasData: boolean;
  hidden: Movie[];
  disabled: boolean;
  onRestore: (movie: Movie) => void;
  onForget: () => void;
}) {
  const [asking, setAsking] = useState(false);
  return (
    <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
      {hidden.length > 0 && (
        <details className="w-full">
          <summary className="text-link w-fit min-h-11 content-center">
            Films you’re not interested in ({hidden.length})
          </summary>
          <ul className="mb-4 border-t border-rule">
            {hidden.map((movie) => (
              <li
                key={movie.id}
                className="flex items-center gap-3 border-b border-rule py-1"
              >
                <span className="min-w-0 flex-1">
                  {formatTitle(movie.title)} {movie.year}
                </span>
                <button
                  type="button"
                  disabled={disabled}
                  aria-label={`Show ${movie.title} again`}
                  className="text-link min-h-11"
                  onClick={() => onRestore(movie)}
                >
                  Show again
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p>
        {isDemo
          ? "Your ratings and lists are saved in this browser only."
          : "Your ratings and lists are saved under a random ID kept in a cookie on this browser. We don’t ask for your name or email."}
      </p>
      {hasData &&
        (asking ? (
          <span
            role="group"
            aria-label="Delete my saved data"
            className="flex gap-2"
          >
            <button
              type="button"
              className="btn btn--small"
              onClick={() => {
                setAsking(false);
                onForget();
              }}
            >
              Yes, delete everything
            </button>
            <button
              type="button"
              className="btn btn--quiet btn--small"
              onClick={() => setAsking(false)}
            >
              Keep it
            </button>
          </span>
        ) : (
          <button
            type="button"
            disabled={disabled}
            className="text-link min-h-11"
            onClick={() => setAsking(true)}
          >
            Delete my saved data
          </button>
        ))}
    </div>
  );
}
