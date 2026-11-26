import { useI18n } from "../i18n";
import type { CSSProperties } from "react";
import { dayLabel, type Scene } from "./scene";

const MAX_CELLS = 100;
const jobColors = ["var(--m-blue)", "var(--m-teal)", "var(--m-purple)", "var(--m-gold)"];

/** The modeled heap: one cell per unit of the memory budget, coloured by the job that holds it. */
export function Heap({ scene, beat }: { scene: Scene; beat: number }) {
  const { t, locale } = useI18n();
  const allocationLabel = (label: string) => {
    const date = scene.dates.find((value) => dayLabel(value) === label);
    return date ? dayLabel(date, locale) : t(label);
  };
  const unit = Math.max(1, Math.ceil(scene.budget / MAX_CELLS));
  const cells = Math.ceil(scene.budget / unit);
  const jobs = [...new Set(scene.heap.map((item) => item.job))];
  const owner: (number | undefined)[] = Array.from({ length: cells });
  const labels: (string | undefined)[] = Array.from({ length: cells });
  let cursor = 0;
  for (const item of scene.heap) {
    const span = Math.max(1, Math.round(item.units / unit));
    labels[cursor] = item.label;
    for (let index = 0; index < span && cursor < cells; index++) owner[cursor++] = jobs.indexOf(item.job);
  }
  const spill = scene.overflow > 0 ? Math.min(60, Math.ceil((scene.overflow - scene.budget) / unit)) : 0;
  const style = { "--beat": `${Math.max(beat, 1)}ms` } as CSSProperties;
  return (
    <section className={`heap ${scene.overflow ? "heap-overflow" : ""} ${scene.crashed ? "heap-wiped" : ""}`}
      aria-label={t("Modeled heap")} style={style}>
      <header className="heap-head">
        <span>{t("heap")}</span>
        <span className="heap-stat"><b>{scene.overflow || scene.buffer}</b> / {scene.budget}</span>
        <span className="heap-stat">{t("peak")} <b>{scene.peak}</b></span>
        {unit > 1 && <span className="heap-unit">{t("1 cell = {units} units", { units: unit })}</span>}
      </header>
      <div className="heap-grid" aria-hidden="true">
        {owner.map((job, index) => (
          <i key={index} style={{ "--i": index, background: scene.overflow ? "var(--m-red)" : job === undefined ? undefined : jobColors[job % jobColors.length] } as CSSProperties}
            className={job !== undefined || scene.overflow ? "on" : undefined}>{labels[index] && !scene.overflow ? <em>{allocationLabel(labels[index])}</em> : null}</i>
        ))}
      </div>
      {spill > 0 && (
        <div className="heap-spill" aria-hidden="true">
          {Array.from({ length: spill }, (_, index) => <i key={index} style={{ "--i": index } as CSSProperties} />)}
        </div>
      )}
      <ul className="heap-legend">
        {scene.overflow > 0 && <li className="heap-error">{t("{units} units don’t fit", { units: scene.overflow - scene.budget })}</li>}
        {scene.crashed && <li className="heap-error">{t("process restarted: heap wiped")}</li>}
        {!scene.overflow && !scene.crashed && scene.heap.length === 0 && <li className="heap-idle">{t("empty")}</li>}
        {scene.heap.map((item) => (
          <li key={item.key}><i style={{ background: jobColors[jobs.indexOf(item.job) % jobColors.length] }} />
            {item.job} · {allocationLabel(item.label)} · {item.units}u</li>
        ))}
      </ul>
    </section>
  );
}
