import { useI18n } from "../i18n";
import { useEffect, useRef, useState } from "react";
import { numericSettings, parseConfig, type Chapter, type Config } from "../chapters/catalog";
import type { RuntimeState } from "../runtime/client";

export function Controls({
  chapter, config, runtime, animating, prediction, onPredict, onConfigure, onImport, onRun, onStep, onPause, onReset, onExport,
}: {
  chapter: Chapter;
  config: Config;
  runtime: RuntimeState;
  animating: boolean;
  prediction?: string;
  onPredict: (value: string) => void;
  onConfigure: (config: Config) => void;
  onImport: (file: File) => Promise<void>;
  onRun: () => void;
  onStep: () => void;
  onPause: () => void;
  onReset: () => void;
  onExport?: () => void;
}) {
  const { t } = useI18n();
  const [guess, setGuess] = useState("");
  const [error, setError] = useState("");
  const [importing, setImporting] = useState(false);
  const focusAfterPrediction = useRef(false);
  const runButton = useRef<HTMLButtonElement>(null);
  const runStatus = useRef<HTMLParagraphElement>(null);
  const busy = animating || runtime.play === "running" || runtime.play === "pausing" || runtime.play === "step";
  const needsPrediction = chapter.id === "retry" && !prediction;
  const canRun = runtime.runtime === "ready" && !busy && !needsPrediction && !importing;
  const status = ({ running: "Running", step: "Stepping", pausing: "Finishing this batch", paused: "Paused", idle: "Ready to run" })[runtime.play];
  const outcome = runtime.snapshot?.outcome;
  const statusText = animating ? "Playing animation" : outcome === "complete" ? "Run finished" : outcome === "failed" ? "Run stopped" : status;
  // Suggest one local experiment action, never auto-start a run or navigate chapters.
  const nextPreset = !busy && !needsPrediction && !importing && runtime.runtime === "ready"
    ? chapter.id === "retry" && outcome === "complete" && config.policy === "naive" ? "safe"
      : chapter.id === "memory" && outcome === "failed" && config.chunk_days !== 1 ? "daily"
      : chapter.id === "boundaries" && outcome === "complete" && config.topology === "modular" ? "worker"
      : undefined
    : undefined;
  const suggestRun = canRun && !outcome;
  const suggestLock = needsPrediction && Boolean(guess) && !busy && !importing;

  const daysPerChunk = chapter.id === "memory" && (config.fixture ?? "memory") === "memory" ? 30 : 1;
  const values = {
    chunk_days: config.chunk_days ?? daysPerChunk,
    concurrency: config.concurrency ?? (config.fixture === "memory-concurrent" ? 2 : 1),
    memory_budget: config.memory_budget ?? 100,
  };

  useEffect(() => {
    if (!prediction) return;
    if (focusAfterPrediction.current) {
      focusAfterPrediction.current = false;
      (canRun ? runButton : runStatus).current?.focus();
    } else if (canRun && document.activeElement === runStatus.current) {
      runButton.current?.focus();
    }
  }, [canRun, prediction]);

  function configure(next: Config) {
    setError("");
    onConfigure(next);
  }

  return (
    <section className="experiment" aria-labelledby="experiment-heading">
      <h2 id="experiment-heading">{t("Experiment")}</h2>
      {needsPrediction && (
        <form className="prediction" onSubmit={(event) => {
          event.preventDefault();
          if (!guess) return;
          focusAfterPrediction.current = true;
          onPredict(guess);
        }}>
          <fieldset>
            <legend>{t("What total will the report show after redelivery?")}</legend>
            {["25", "50"].map((value) => (
              <label key={value}><input type="radio" name="prediction" value={value} checked={guess === value}
                onChange={() => setGuess(value)} /> {t("{count} units", { count: value })}</label>
            ))}
          </fieldset>
          <button type="submit" className={suggestLock ? "next-action" : undefined} disabled={!guess}>{t("Lock prediction")}</button>
        </form>
      )}
      {prediction && <p className="locked-prediction">{t("Your prediction:")} <strong>{t("{count} units", { count: prediction })}</strong></p>}
      {chapter.presets.length > 0 && !needsPrediction && (
        <div className="presets" role="group" aria-label={t("Experiment presets")}>
          {chapter.presets.map((preset) => {
            const active = numericSettings.every(({ key }) => preset.config[key] === config[key]) &&
              preset.config.fixture === config.fixture && preset.config.topology === config.topology &&
              preset.config.policy === config.policy;
            return (
              <button type="button" key={preset.id} className={nextPreset === preset.id ? "next-action" : undefined} disabled={busy} aria-pressed={active}
                onClick={() => configure(preset.config)}>{t(preset.title)}</button>
            );
          })}
        </div>
      )}
      <div className="playback">
        <button ref={runButton} className={suggestRun ? "primary next-action" : "primary"} type="button" disabled={!canRun} onClick={onRun}>{t("Run experiment")}</button>
        <button type="button" disabled={!canRun} onClick={onStep}>{t("Step")}</button>
        <button type="button" disabled={runtime.play !== "running"} onClick={onPause}>{t("Pause")}</button>
        <button className="text-button" type="button" onClick={() => { setGuess(""); setError(""); onReset(); }}>{t("Reset chapter")}</button>
      </div>
      <p ref={runStatus} tabIndex={-1} className={`run-status ${outcome === "failed" ? "failed-text" : ""}`} aria-label={t("Run status")} aria-live="polite">
        {t(runtime.runtime === "loading" ? "Loading local Python" : runtime.runtime === "unavailable" ? "Local Python unavailable" : statusText)}
      </p>
      {runtime.snapshot?.reason && <p role="alert" className="run-error">{t(runtime.snapshot.reason)}</p>}
      <details className="advanced">
        <summary>{t("Advanced settings")}</summary>
        <div className="advanced-panel">
        <form onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          const policy = form.get("policy");
          try {
            configure(parseConfig({
              ...config,
              ...Object.fromEntries(numericSettings.map(({ key }) => [key, Number(form.get(key))])),
              ...(policy === "safe" || policy === "naive" ? { policy } : {}),
            }));
          } catch (error) {
            setError(error instanceof Error ? error.message : String(error));
          }
        }} key={JSON.stringify(config)}>
          <fieldset disabled={busy || needsPrediction}>
            <legend>{t("Custom run")}</legend>
            <div className="numeric-settings">
              {numericSettings.map(({ key, label, min, max }) => (
                <label key={key}>{t(label)}<input name={key} type="number" min={min} max={max} step={1} required defaultValue={values[key]} /></label>
              ))}
              <label>{t("Write policy")}
                <select name="policy" defaultValue={config.policy ?? "safe"}>
                  <option value="safe">{t("Count each order once")}</option>
                  <option value="naive">{t("Add every delivery")}</option>
                </select>
              </label>
            </div>
            <button type="submit">{t("Apply settings")}</button>
          </fieldset>
        </form>
        <div className="run-files">
          <label>{t("Import run")}<input disabled={busy || importing} type="file" accept=".json,application/json"
            onChange={async (event) => {
              const input = event.currentTarget;
              const file = input.files?.[0];
              input.value = "";
              if (!file) return;
              setImporting(true);
              try {
                setError("");
                await onImport(file);
              } catch (error) {
                setError(error instanceof Error ? error.message : String(error));
              } finally {
                setImporting(false);
              }
            }} /></label>
          <button type="button" onClick={onExport} disabled={!onExport}>{t("Export run")}</button>
        </div>
        </div>
      </details>
      {error && <p role="alert" className="run-error">{t(error)}</p>}
    </section>
  );
}
