import { useEffect, useMemo, useState } from "react";
import type { TraceEvent } from "../runtime/model";
import { readingBeats } from "./pacing";

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/**
 * Replays trace events one beat at a time so the stage can animate each transition.
 * The Python run usually finishes long before the animation; `revealed` tells the page
 * when the picture has caught up so numbers are not shown ahead of the story.
 */
export function usePlayhead(trace: TraceEvent[], _finished: boolean, speed: number) {
  const [count, setCount] = useState(0);
  const [reduced, setReduced] = useState(prefersReducedMotion);
  const first = trace[0];

  useEffect(() => {
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!query) return;
    const update = () => setReduced(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  // A new run (or a cleared one) starts the animation over.
  useEffect(() => setCount(0), [first]);

  const total = trace.length;
  const shown = reduced ? total : Math.min(count, total);
  const beats = useMemo(() => readingBeats(trace), [trace]);
  const beat = Math.round((beats[Math.max(0, shown - 1)] ?? 1_500) / Math.max(0.25, speed));

  useEffect(() => {
    if (shown >= total) return;
    const timer = window.setTimeout(() => setCount(shown + 1), shown === 0 ? 250 : beat);
    return () => window.clearTimeout(timer);
  }, [shown, total, beat]);

  return {
    shown,
    beat: reduced ? 0 : beat,
    revealed: shown >= total,
    skip: () => setCount(Number.MAX_SAFE_INTEGER),
    replay: () => setCount(0),
  };
}
