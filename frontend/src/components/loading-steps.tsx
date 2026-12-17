"use client";

import { useEffect, useState } from "react";
import { Check } from "lucide-react";

/** How long each step stays up. The request waits for all steps, so a fast
 *  answer still shows the work behind it; a slow one holds on the last step. */
export const STEP_MS = 450;

export function LoadingSteps({ steps }: { steps: string[] }) {
  const [active, setActive] = useState(0);

  useEffect(() => {
    if (active >= steps.length - 1) return;
    const timer = setTimeout(() => setActive((step) => step + 1), STEP_MS);
    return () => clearTimeout(timer);
  }, [active, steps.length]);

  return (
    <ol className="space-y-3" aria-label="Progress">
      {steps.map((step, index) => {
        const state =
          index < active ? "done" : index === active ? "active" : "waiting";
        return (
          <li
            key={step}
            className={`flex items-center gap-3 transition-colors duration-300 ${
              state === "done"
                ? "text-ink-2"
                : state === "active"
                  ? "text-ink"
                  : "text-muted"
            }`}
          >
            <span className="grid size-5 shrink-0 place-items-center">
              {state === "done" ? (
                <Check
                  size={16}
                  strokeWidth={2}
                  className="text-accent"
                  aria-hidden="true"
                />
              ) : state === "active" ? (
                <span
                  aria-hidden="true"
                  className="size-2 animate-pulse bg-accent"
                />
              ) : (
                <span aria-hidden="true" className="size-1.5 bg-rule" />
              )}
            </span>
            <span>
              {step}
              {state === "active" && "…"}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
