import { useEffect, useMemo, useRef, useState } from "react";
import { chapterById, chapters, isChapterId, localCommand, type ChapterId, type Config, type Policy, type SourceRef } from "./chapters/catalog";
import { Controls } from "./components/Controls";
import { Report } from "./components/Report";
import { loadSources, Source, type Sources } from "./components/Source";
import { Trace } from "./components/Trace";
import { RuntimeClient, type RuntimeState } from "./runtime/client";
import type { TraceEvent } from "./runtime/model";
import { exportRun, importRun, readSettings, saveSettings } from "./runtime/runFiles";
import { watchOffline, type OfflineState } from "./offline";
import { CodeTicker } from "./stage/CodeTicker";
import { Heap } from "./stage/Heap";
import { caption, fold, sceneDates } from "./stage/scene";
import { Stage } from "./stage/Stage";
import { usePlayhead } from "./stage/usePlayhead";
import { LoadControls } from "./stage/LoadControls";
import { lessons } from "./stage/lessons";
import { hasOnboarded, Onboarding } from "./stage/Onboarding";
import { LanguageSelect, useI18n } from "./i18n";
import { startFresh } from "./runtime/startFresh";

type Panel = "story" | "trace" | "source";
type SourceSelection = SourceRef | { eventKind: string };
const panels: { id: Panel; name: string }[] = [
  { id: "story", name: "Story" }, { id: "trace", name: "Trace" }, { id: "source", name: "Source" },
];

function readRoute(): ChapterId | undefined {
  const route = window.location.hash.slice(1);
  return isChapterId(route) ? route : undefined;
}

export default function App() {
  const { t, locale } = useI18n();
  const [chapterId, setChapter] = useState(() => readRoute() ?? "report");
  const chapter = chapterById(chapterId);
  const [config, setConfig] = useState(chapter.config);
  const [runtime, setRuntime] = useState<RuntimeState>({ runtime: "loading", play: "idle", trace: [] });
  const [panel, setPanel] = useState<Panel | null>(null);
  const [showCode, setShowCode] = useState(false);
  const [guide, setGuide] = useState(() => !hasOnboarded());
  const [sourceSelection, setSourceSelection] = useState<SourceSelection>(chapter.sources[0]);
  const [prediction, setPrediction] = useState<string>();
  const [retryTotals, setRetryTotals] = useState<Partial<Record<Policy, number>>>({});
  const [sources, setSources] = useState<Sources>();
  const [sourceError, setSourceError] = useState<string>();
  const [sourceAttempt, setSourceAttempt] = useState(0);
  const [settingsChecked, setSettingsChecked] = useState(false);
  const [offlineState, setOfflineState] = useState<OfflineState>("preparing");
  const [offlineAttempt, setOfflineAttempt] = useState(0);
  const [enableOfflineSetup, setEnableOfflineSetup] = useState(() => Boolean(navigator.serviceWorker?.controller));
  const client = useRef<RuntimeClient>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const panelHeader = useRef<HTMLButtonElement>(null);
  const navigation = useRef<HTMLElement>(null);
  const route = useRef(chapterId);
  const revision = useRef(0);
  const didNavigate = useRef(false);
  const snapshot = runtime.snapshot;
  const trace = runtime.trace;
  const finished = snapshot !== undefined && snapshot.outcome !== "running";
  const playhead = usePlayhead(trace, finished, 1);
  const dates = useMemo(() => sceneDates(config, snapshot?.coverage.expected, trace), [config, snapshot, trace]);
  const scene = useMemo(() => fold(config, dates, trace, playhead.shown), [config, dates, trace, playhead.shown]);
  const finalScene = useMemo(() => fold(config, dates, trace, trace.length), [config, dates, trace]);
  const codeRunning = runtime.play === "running" || runtime.play === "pausing" || runtime.play === "step" || !playhead.revealed;
  const current = playhead.shown > 0 ? trace[playhead.shown - 1] : undefined;
  const visibleTrace = useMemo(() => trace.slice(0, playhead.shown), [trace, playhead.shown]);
  // Numbers stay hidden until the animation has caught up with the Python run.
  const shownSnapshot = playhead.revealed ? snapshot : undefined;

  function applyConfig(next: Config): void {
    revision.current++;
    client.current?.clearRun();
    setConfig(next);
  }

  function navigate(next: ChapterId, settings = chapterById(next).config): void {
    const chapter = chapterById(next);
    route.current = next;
    didNavigate.current = true;
    setChapter(next);
    applyConfig(settings);
    setPanel(null);
    setPrediction(undefined);
    setRetryTotals({});
    setSourceSelection(chapter.sources[0]);
  }

  useEffect(() => {
    const session = new RuntimeClient(setRuntime);
    client.current = session;
    session.reset();
    return () => session.dispose();
  }, []);

  useEffect(() => {
    if (runtime.runtime !== "loading") setEnableOfflineSetup(true);
  }, [runtime.runtime]);

  useEffect(() => {
    if (enableOfflineSetup) return watchOffline(setOfflineState, offlineAttempt > 0);
  }, [enableOfflineSetup, offlineAttempt]);

  useEffect(() => {
    const onHashChange = () => {
      const id = readRoute() ?? "report";
      if (id !== route.current) navigate(id);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    const activeLink = navigation.current?.querySelector("a[aria-current]");
    const list = activeLink?.closest("ol");
    if (activeLink instanceof HTMLElement && list && list.scrollWidth > list.clientWidth) {
      list.scrollLeft = activeLink.offsetLeft - list.offsetLeft - 12;
    }
    if (didNavigate.current) title.current?.focus();
  }, [chapterId]);

  useEffect(() => {
    const request = new AbortController();
    loadSources(request.signal).then((metadata) => {
      if (!request.signal.aborted) setSources(metadata);
    }).catch((error: Error) => {
      if (!request.signal.aborted) setSourceError(error.message);
    });
    return () => request.abort();
  }, [sourceAttempt]);

  useEffect(() => {
    if (!sources || settingsChecked) return;
    const stored = readSettings(sources.releaseId);
    const direct = readRoute();
    if (stored && revision.current === 0 && (!direct || direct === stored.scenario_id)) {
      if (stored.scenario_id !== route.current) {
        navigate(stored.scenario_id, stored);
        window.history.replaceState(null, "", `#${stored.scenario_id}`);
      } else {
        setConfig(stored);
      }
    }
    setSettingsChecked(true);
  }, [sources, settingsChecked]);

  useEffect(() => {
    if (sources && settingsChecked) saveSettings(sources.releaseId, config);
  }, [config, sources, settingsChecked]);

  useEffect(() => {
    const policy = snapshot?.config.policy;
    if (snapshot?.config.scenario_id === "retry" && snapshot.outcome === "complete" && policy) {
      setRetryTotals((previous) => ({ ...previous, [policy]: snapshot.report.total }));
    }
  }, [snapshot]);

  function play(mode: "running" | "step", settings = config): void {
    revision.current++;
    client.current?.play(settings, mode);
  }

  function retrySources(): void {
    setSourceError(undefined);
    setSourceAttempt((attempt) => attempt + 1);
  }

  function retryRuntime(): void {
    client.current?.reset();
    setOfflineAttempt((attempt) => attempt + 1);
  }

  function reset(): void {
    revision.current++;
    retryRuntime();
    setConfig(chapter.config);
    setPrediction(undefined);
    setRetryTotals({});
    setPanel(null);
    setSourceSelection(chapter.sources[0]);
  }

  function inspect(event: TraceEvent): void {
    setSourceSelection({ eventKind: event.kind });
    setPanel("source");
    panelHeader.current?.focus();
  }

  async function loadRun(file: File): Promise<void> {
    const importRevision = revision.current;
    const next = await importRun(file);
    if (revision.current !== importRevision) return;
    if (next.scenario_id !== route.current) {
      navigate(next.scenario_id, next);
      window.location.hash = next.scenario_id;
    } else {
      applyConfig(next);
    }
  }

  const eventKind = "eventKind" in sourceSelection ? sourceSelection.eventKind : undefined;
  const eventSource = eventKind && sources && Object.hasOwn(sources.events, eventKind)
    ? sources.events[eventKind] : undefined;
  const sourceRef = "eventKind" in sourceSelection ? eventSource ?? chapter.sources[0] : sourceSelection;
  const index = chapters.indexOf(chapter);
  const previous = chapters[index - 1];
  const next = chapters[index + 1];
  const runtimeLabel = runtime.runtime === "ready" ? "Python ready" : runtime.runtime === "loading" ? "Python loading" : "Python unavailable";
  const offlineLabel = offlineState === "ready" ? "Offline ready" : offlineState === "preparing"
    ? "Preparing offline access" : "Offline access unavailable";
  const runtimeError = runtime.error?.startsWith("Python could not start. ")
    ? `${t("Python could not start.")} ${t(runtime.error.slice("Python could not start. ".length))}`
    : t(runtime.error ?? "");
  const walkthrough = <a href={`${import.meta.env.BASE_URL}${locale === "fr" ? "recorded-fr.html" : "recorded.html"}`}>{t("Read the walkthrough")}</a>;
  const canExport = sources && snapshot && runtime.play !== "running" && runtime.play !== "pausing" && runtime.play !== "step";
  const retryResult = chapter.id === "retry" && shownSnapshot?.outcome === "complete";
  const lesson = lessons[chapterId];
  const ended = playhead.revealed && trace.length > 0 && finished;
  const reconciliation = visibleTrace.findLast((event) => event.kind === "scheduled_import_verified");

  function toggleFullscreen(): void {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void document.documentElement.requestFullscreen?.().catch(() => undefined);
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.altKey || event.ctrlKey || event.metaKey || target?.closest("input, select, textarea, [contenteditable], .drawer, .onboard, .code-dialog, .ticker-code")) return;
      const step = event.key === "ArrowRight" || event.key === "PageDown" ? 1 : event.key === "ArrowLeft" || event.key === "PageUp" ? -1 : 0;
      if (step) {
        const target = chapters[chapters.findIndex((item) => item.id === route.current) + step];
        if (target) { event.preventDefault(); window.location.hash = target.id; }
      } else if (event.key === "Escape") {
        setPanel(null);
      } else if (event.key === "f" || event.key === "F") {
        toggleFullscreen();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function loadChange(settings: Config): void {
    applyConfig(settings);
    // Re-run immediately so the heap and stage react to the new load.
    window.setTimeout(() => play("running", settings), 0);
  }

  return (
    <div className="deck">
      <a className="skip-link" href="#story" tabIndex={0} onClick={(event) => { event.preventDefault(); title.current?.focus(); }}>{t("Skip to experiment")}</a>
      <header className="deck-top">
        <a href="#report" className="lab-name"><span className="lab-mark" aria-hidden="true"><i /><i /><i /></span>Missing Orders Lab</a>
        <span className="simulation-label">{t("Simulation")}</span>
        <h1 ref={title} tabIndex={-1}>{t(chapter.title)}</h1>
        <span className="deck-count" aria-hidden="true">{index + 1} / {chapters.length}</span>
        <LanguageSelect />
        <div className="runtime-label" id="runtime-status" role="status" data-runtime={runtime.runtime}
          title={runtime.pythonVersion ? t("Python {version} runs locally in this browser", { version: runtime.pythonVersion }) : undefined}>
          <i aria-hidden="true" />{t(runtimeLabel)}
        </div>
      </header>

      <div className="deck-toolbar">
        <Controls key={chapterId} chapter={chapter} config={config} animating={trace.length > 0 && !playhead.revealed} runtime={playhead.revealed ? runtime : { ...runtime, snapshot: undefined }} prediction={prediction}
          onPredict={setPrediction} onConfigure={applyConfig} onImport={loadRun}
          onRun={() => play("running")} onStep={() => play("step")}
          onPause={() => client.current?.pause()} onReset={reset}
          onExport={canExport ? () => exportRun(sources.releaseId, snapshot, trace) : undefined} />
      </div>

      <main className="deck-main" id="story" tabIndex={-1}>
        <section className="theater" aria-label={t("Animated simulation")}>
          <div className="theater-main">
            {runtime.error && (
              <div className="runtime-error" role="alert">
                <p>{runtimeError}</p>
                {runtime.runtime === "unavailable" && <button type="button" onClick={retryRuntime}>{t("Retry")}</button>}
              </div>
            )}
            {chapterId === "memory" && (
              <LoadControls config={config} disabled={runtime.runtime !== "ready" || runtime.play === "running" || runtime.play === "pausing"}
                onChange={loadChange} />
            )}
            <Stage scene={scene} finalScene={finalScene} event={current} beat={playhead.beat}
              showFrames={chapterId === "boundaries"} show={lesson.show} context={t(lesson.context)} watch={t(lesson.watch)} prompt={t(chapter.prompt)}
              revealed={playhead.revealed} onReplay={playhead.replay} onSkip={playhead.skip} />
            <p className="stage-caption" aria-live="polite"><span key={current?.sequence ?? 0}>{caption(current, scene, t, locale)}</span></p>
            {ended && <p className="takeaway"><b>{t("Takeaway")}</b> {t(lesson.takeaway(finalScene, config))}</p>}
            {chapterId === "boundaries" && scene.topologyNote && <p className="stage-subcaption">{t(scene.topologyNote)}</p>}
            {retryResult && retryTotals.naive !== undefined && retryTotals.safe !== undefined && (
              <div className="finding">
                <dl className="retry-comparison" aria-label={t("Retry results")}>
                  <div><dt>{t("Add every delivery")}</dt><dd>{t("{count} units", { count: retryTotals.naive })}</dd></div>
                  <div><dt>{t("Count each order once")}</dt><dd>{t("{count} units", { count: retryTotals.safe })}</dd></div>
                </dl>
              </div>
            )}
            {chapterId === "recovery" && reconciliation && (
              <div className="finding">
                <strong>{t(reconciliation.details.matches === true ? "Report verified after the next scheduled import." : "Report reconciliation failed.")}</strong>
                <span>{t("Source and report totals: {source} and {report} units.", { source: String(reconciliation.details.source_total), report: String(reconciliation.details.reported_total) })}</span>
              </div>
            )}
          </div>
          <div className="theater-side">
            <button type="button" className="code-toggle" aria-expanded={showCode} onClick={() => setShowCode(!showCode)}>
              {t(showCode ? "Hide the Python code" : "Show the Python code running")}
            </button>
            {showCode && <CodeTicker running={codeRunning} sources={sources} error={sourceError} onRetry={retrySources} event={current} config={config} beat={playhead.beat} />}
            {lesson.show.heap && <Heap scene={scene} beat={playhead.beat} />}
            <Report chapter={chapterId} snapshot={chapterId === "retry" && !prediction ? undefined : shownSnapshot} trace={visibleTrace} />
          </div>
        </section>
      </main>

      <footer className="deck-bottom">
        <button type="button" className="deck-nav" disabled={!previous} onClick={() => previous && (window.location.hash = previous.id)}>
          <span aria-hidden="true">‹</span> {t("Previous")}
        </button>
        <nav aria-label={t("Chapters")} ref={navigation}>
          <ol>{chapters.map((item, position) => (
            <li key={item.id}><a href={`#${item.id}`} aria-current={chapterId === item.id ? "page" : undefined} title={t(item.title)}>
              <span>{position + 1}</span><b>{t(item.title)}</b>
            </a></li>
          ))}</ol>
        </nav>
        <button type="button" className="deck-nav" disabled={!next} onClick={() => next && (window.location.hash = next.id)}>
          {t("Next")} <span aria-hidden="true">›</span>
        </button>
        <div className="panel-selector" role="group" aria-label={t("Evidence view")}>
          {panels.map(({ id, name }) => (
            <button key={id} type="button" aria-pressed={panel === id} onClick={() => setPanel(panel === id ? null : id)}
              ref={id === "source" ? panelHeader : undefined}>{t(name)}{id === "trace" && trace.length > 0 && <span aria-hidden="true"> {trace.length}</span>}</button>
          ))}
        </div>
        <div className="deck-status">
          <span id="offline-status" role="status">{t(offlineLabel)}</span>
          {offlineState === "unavailable" && !import.meta.env.DEV && (
            <button type="button" onClick={() => setOfflineAttempt((attempt) => attempt + 1)}>{t("Retry offline setup")}</button>
          )}
          {walkthrough}
          <a className="repository-link" href="https://github.com/mmodoucham/pycon-missing-orders-playground" target="_blank" rel="noopener noreferrer">{t("GitHub repository")}</a>
          <button type="button" className="start-fresh" onClick={startFresh} title={t("Clear saved settings and return to the welcome guide")}>{t("Start fresh")}</button>
          <button type="button" className="deck-help" onClick={() => setGuide(true)} aria-label={t("How this lab works")} title={t("How this lab works")}>?</button>
          <button type="button" className="deck-full" onClick={toggleFullscreen} aria-label={t("Toggle full screen")} title={t("Full screen (F)")}>⛶</button>
        </div>
      </footer>

      {guide && <Onboarding onClose={() => setGuide(false)} />}

      {panel && (
        <aside className="drawer" aria-label={t("Experiment evidence")}>
          <button type="button" className="drawer-close" onClick={() => setPanel(null)} aria-label={t("Close panel")}>×</button>
          {panel === "story" && (
            <div className="story">
              <h2>{t(chapter.title)}</h2>
              <p>{t(chapter.body)}</p>
              <p className="story-prompt">{t(chapter.prompt)}</p>
              <p>{t("Python runs in your browser. The orders, queue, service boundaries, and memory limits are simulated.")}</p>
              {offlineState !== "ready" && <p>{t("Open the lab online and wait for Offline ready before disconnecting.")}</p>}
              <p><a href="https://github.com/mmodoucham/pycon-missing-orders-playground">{t("Code and exercises on GitHub")}</a>{" · "}<a href="https://github.com/mmodoucham/pycon-missing-orders-playground/releases/latest">{t("Download the release")}</a></p>
              {!import.meta.env.DEV && <p><a href={`${import.meta.env.BASE_URL}THIRD_PARTY_NOTICES.md`}>{t("Third-party notices")}</a></p>}
              <details>
                <summary>{t("Run the source locally")}</summary>
                <p>{t("Clone")} <code>git clone https://github.com/mmodoucham/pycon-missing-orders-playground.git</code>, {t("then enter")} <code>cd pycon-missing-orders-playground</code>.</p>
                <p>{t("In the workshop repository, sync the Python environment with")} <code>uv sync --locked</code>. {t("Run this chapter with")} <code>{localCommand(config)}</code>.</p>
              </details>
            </div>
          )}
          {panel === "trace" && <Trace events={trace} inspect={inspect} />}
          {panel === "source" && <>
            {eventKind && sources && !eventSource && (
              <p>{t("Source mapping is unavailable for this event. Browse the chapter source below.")}</p>
            )}
            <Source sources={sources} error={sourceError} reference={sourceRef}
              choices={chapter.sources} onSelect={setSourceSelection} onRetry={retrySources} />
          </>}
        </aside>
      )}
    </div>
  );
}
