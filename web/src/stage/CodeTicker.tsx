import { useI18n } from "../i18n";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { CodeViewer, type CodeDocument } from "./CodeViewer";
import type { Config } from "../chapters/catalog";
import type { Sources } from "../components/Source";
import type { TraceEvent } from "../runtime/model";

interface Focus { path: string; line: number; function: string }

function functionRange(lines: string[], name: string): [number, number] | undefined {
  const declaration = new RegExp(`^ *(?:async )?(?:def|class) ${name}(?:\\(|:)`);
  const start = lines.findIndex((line) => declaration.test(line));
  if (start < 0) return undefined;
  const indent = lines[start].length - lines[start].trimStart().length;
  let end = start + 1;
  while (end < lines.length) {
    const current = lines[end];
    if (current.trim() && current.length - current.trimStart().length <= indent && !/^[)\]]/.test(current.trim())) break;
    end++;
  }
  return [start, end];
}

/** Policy-specific lines make the retry lesson visible in the code itself. */
const policyLines: Record<string, RegExp> = {
  naive: /by_day = accumulate_naive\(/,
  safe: /by_day = rebuild_totals\(/,
};

/** Find the line of Python that produced an event: the emitting call when it can be found, else the mapped function. */
export function locate(sources: Sources, event: TraceEvent): Focus | undefined {
  const ref = Object.hasOwn(sources.events, event.kind) ? sources.events[event.kind] : undefined;
  const quoted = `"${event.kind}"`;
  if (ref) {
    const lines = sources.files[ref.path].content.split("\n");
    const range = functionRange(lines, ref.function);
    if (range) {
      const policy = typeof event.details.policy === "string" ? policyLines[event.details.policy] : undefined;
      for (const pattern of [policy, quoted].filter(Boolean)) {
        for (let index = range[0]; index < range[1]; index++) {
          const line = lines[index];
          if (typeof pattern === "string" ? line.includes(pattern) : pattern?.test(line)) {
            return { path: ref.path, line: index, function: ref.function };
          }
        }
      }
    }
  }
  // Emitting calls look like `job, "orders_saved", ...` or `case "repair":`.
  const emit = new RegExp(`^\\s*(?:\\w+, |case )${quoted}`);
  for (const file of Object.values(sources.files)) {
    const lines = file.content.split("\n");
    const index = lines.findIndex((line) => emit.test(line));
    if (index >= 0) {
      const owner = lines.slice(0, index).findLastIndex((line) => /^\s*(?:async )?def /.test(line));
      return { path: file.path, line: index, function: owner >= 0 ? lines[owner].trim().replace(/^(?:async )?def (\w+).*/, "$1") : "" };
    }
  }
  if (!ref) return undefined;
  const lines = sources.files[ref.path].content.split("\n");
  const range = functionRange(lines, ref.function);
  return range ? { path: ref.path, line: range[0], function: ref.function } : undefined;
}

const token = /(#.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|\b(def|class|return|if|elif|else|for|in|while|match|case|with|as|import|from|raise|try|except|finally|not|and|or|is|None|True|False|yield|lambda|async|await)\b|\b(\d+)\b|(\w+)(?=\()/g;

function highlight(line: string) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of line.matchAll(token)) {
    const index = match.index ?? 0;
    if (index > last) parts.push(line.slice(last, index));
    const kind = match[1] ? "c" : match[2] ? "s" : match[3] ? "k" : match[4] ? "n" : "f";
    parts.push(<span key={index} className={`tok-${kind}`}>{match[0]}</span>);
    last = index + match[0].length;
  }
  if (last < line.length) parts.push(line.slice(last));
  return parts;
}

export function CodeTicker({ sources, error, onRetry, event, config, beat, running }: {
  sources?: Sources; error?: string; onRetry: () => void; event?: TraceEvent; config: Config; beat: number; running: boolean;
}) {
  const { t } = useI18n();
  const pane = useRef<HTMLPreElement>(null);
  const expandButton = useRef<HTMLButtonElement>(null);
  const [expanded, setExpanded] = useState<CodeDocument>();
  const focus = useMemo(() => sources && event ? locate(sources, event) : undefined, [sources, event]);
  const fallback = useMemo(() => {
    if (!sources) return undefined;
    const path = config.scenario_id === "retry" ? "src/smallteams/importer.py" : "src/smallteams/scheduler.py";
    return Object.hasOwn(sources.files, path) ? { path, line: 0, function: "" } : undefined;
  }, [sources, config.scenario_id]);
  const shown = focus ?? fallback;
  const path = shown?.path;
  const rendered = useMemo(() => {
    const content = path && sources && Object.hasOwn(sources.files, path) ? sources.files[path].content : "";
    return content.split("\n").map((line) => highlight(line));
  }, [sources, path]);
  const active = shown?.line ?? 0;
  const style = { "--beat": `${Math.max(beat, 1)}ms` } as CSSProperties;

  useEffect(() => {
    const element = pane.current;
    if (!element) return;
    element.scrollLeft = 0;
    if (running || !focus) element.scrollTop = 0;
    else {
      const line = element.querySelector<HTMLElement>(".ticker-line.active");
      if (line) element.scrollTop = Math.max(0, line.offsetTop - element.clientHeight * 0.42);
    }
    // Only a new file/event or playback transition repositions the reader, not unrelated renders.
  }, [running, path, active]);

  return (
    <section className={`ticker ${running ? "ticker-running" : "ticker-reading"}`} aria-label={t("Running Python")} style={style}>
      <header className="ticker-head">
        <span className="ticker-file">{shown ? shown.path.split("/").at(-1) : "python"}</span>
        {focus?.function && <code className="ticker-fn">{focus.function}()</code>}
        <span className="ticker-tick" aria-label={t("Simulation tick")}>{t("tick")} <b key={event?.tick}>{event?.tick ?? 0}</b></span>
        <button ref={expandButton} type="button" className="ticker-expand" disabled={!sources || Boolean(error) || !path}
          onClick={() => path && setExpanded({ path, lines: rendered })}>{t("Expand code")}</button>
      </header>
      {error && <div className="ticker-empty" role="alert">
        <p>{t(error)}</p>
        <button type="button" onClick={onRetry}>{t("Reload source")}</button>
      </div>}
      {!error && !sources && <p className="ticker-empty" role="status">{t("Loading code…")}</p>}
      {!error && sources && (
        <pre ref={pane} className="ticker-code" aria-hidden={running || undefined} tabIndex={running ? undefined : 0}
          role={running ? undefined : "region"} aria-label={t("Python source code")}>
          {running && focus && <span className="ticker-bar" />}
          {/* The file scrolls under a fixed reading line, like a teleprompter. */}
          <code key={path} className="ticker-scroll" style={running ? { transform: `translateY(calc(-1lh * ${active + 0.5}))` } : undefined}>
            {rendered.map((line, number) => (
              <span key={number} className={focus?.line === number ? "ticker-line active" : "ticker-line"}>
                <span className="ticker-no">{number + 1}</span>
                {focus?.line === number && <span className="ticker-arrow">▶</span>}
                {line}{"\n"}
              </span>
            ))}
          </code>
        </pre>
      )}
      {event && <p className="ticker-event"><code>{event.kind}</code></p>}
      {expanded && <CodeViewer document={expanded} restoreFocus={expandButton.current} onClose={() => setExpanded(undefined)} />}
    </section>
  );
}
