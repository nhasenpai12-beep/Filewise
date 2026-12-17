import { useState } from "react";

/** What is kept about the visitor, and the button that removes it. */
export function SavedData({
  isDemo,
  hasData,
  disabled,
  onForget,
}: {
  isDemo: boolean;
  hasData: boolean;
  disabled: boolean;
  onForget: () => void;
}) {
  const [asking, setAsking] = useState(false);
  return (
    <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
      <p>
        {isDemo
          ? "Your ratings and watchlist are saved in this browser only."
          : "Your ratings and watchlist are saved under a random ID kept in a cookie on this browser. We don’t ask for your name or email."}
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
