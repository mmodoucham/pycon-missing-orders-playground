import { useI18n } from "../i18n";
import { useEffect, useRef, useState } from "react";
import { parseConfig, type Config } from "../chapters/catalog";
import scenarioCatalog from "../../../scenarios/catalog.json";

const limits = scenarioCatalog.limits;

type Knob = "concurrency" | "chunk_days" | "memory_budget";
const knobs: { key: Knob; label: string; min: number; max: number; step: number }[] = [
  { key: "concurrency", label: "Parallel fetches", min: limits.concurrency[0], max: limits.concurrency[1], step: 1 },
  { key: "chunk_days", label: "Chunk size (days)", min: limits.chunk_days[0], max: limits.chunk_days[1], step: 1 },
  { key: "memory_budget", label: "Memory budget", min: limits.memory_budget[0], max: limits.memory_budget[1], step: 10 },
];

function current(config: Config): Record<Knob, number> {
  const fixture = config.fixture ?? "memory";
  return {
    concurrency: config.concurrency ?? (fixture === "memory-concurrent" ? 2 : 1),
    chunk_days: config.chunk_days ?? (fixture === "memory" ? 30 : 1),
    memory_budget: config.memory_budget ?? 100,
  };
}

/** Live load knobs: drag one and the memory experiment re-runs with the new load. */
export function LoadControls({ config, disabled, onChange }: {
  config: Config; disabled: boolean; onChange: (config: Config) => void;
}) {
  const { t } = useI18n();
  const [values, setValues] = useState(() => current(config));
  const pending = useRef<number | undefined>(undefined);
  const fixture = config.fixture ?? "memory";
  useEffect(() => setValues(current(config)), [config]);
  useEffect(() => () => window.clearTimeout(pending.current), []);

  function commit(next: Config) {
    window.clearTimeout(pending.current);
    pending.current = window.setTimeout(() => onChange(parseConfig({ ...next, scenario_id: "memory" })), 220);
  }

  return (
    <div className="load-strip" role="group" aria-label={t("Load")}>
      <span className="load-title">{t("load")}</span>
      <div className="load-imports" role="group" aria-label={t("Import load")}>
        {([["memory", "1 shop"], ["memory-concurrent", "2 shops"], ["busy-day", "busy day"]] as const).map(([id, label]) => (
          <button key={id} type="button" aria-pressed={fixture === id} disabled={disabled}
            onClick={() => commit({ ...config, ...values, fixture: id })}>{t(label)}</button>
        ))}
      </div>
      {knobs.map(({ key, label, min, max, step }) => (
        <label key={key}>
          <span>{t(label)} <b>{values[key]}</b></span>
          <input type="range" min={min} max={max} step={step} value={values[key]} disabled={disabled}
            onChange={(event) => {
              const next = { ...values, [key]: Number(event.currentTarget.value) };
              setValues(next);
              commit({ ...config, ...next });
            }} />
        </label>
      ))}
    </div>
  );
}
