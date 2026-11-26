import { useI18n } from "../i18n";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { TraceEvent } from "../runtime/model";
import type { Show } from "./lessons";
import { dayLabel, type Scene } from "./scene";

type Point = { x: number; y: number };

const smooth = (t: number) => t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

function control(a: Point, b: Point, bend: number): Point {
  const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
  const dx = b.x - a.x, dy = b.y - a.y;
  return { x: mx - dy * bend, y: my + dx * bend };
}

function curve(a: Point, b: Point, bend: number): string {
  const c = control(a, b, bend);
  return `M${a.x} ${a.y}Q${c.x} ${c.y} ${b.x} ${b.y}`;
}

/** A dot that travels along a curve and leaves a drawn trail, like Manim's MoveAlongPath + ShowCreation. */
function Particle({ from, to, bend = -0.25, duration, delay = 0, color, label, r = 9 }: {
  from: Point; to: Point; bend?: number; duration: number; delay?: number; color: string; label?: string; r?: number;
}) {
  const dot = useRef<SVGGElement>(null);
  useEffect(() => {
    const element = dot.current;
    if (!element) return;
    const c = control(from, to, bend);
    const start = performance.now() + delay;
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / duration));
      const e = smooth(t);
      const x = (1 - e) ** 2 * from.x + 2 * (1 - e) * e * c.x + e ** 2 * to.x;
      const y = (1 - e) ** 2 * from.y + 2 * (1 - e) * e * c.y + e ** 2 * to.y;
      element.setAttribute("transform", `translate(${x} ${y})`);
      element.style.opacity = String(now < start ? 0 : t > 0.88 ? (1 - t) / 0.12 : 1);
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [from.x, from.y, to.x, to.y, bend, duration, delay]);
  const trail = { animationDuration: `${duration}ms`, animationDelay: `${delay}ms`, stroke: color } as CSSProperties;
  return (
    <>
      <path className="trail" d={curve(from, to, bend)} pathLength={1} style={trail} />
      <g ref={dot} style={{ opacity: 0 }} className="particle">
        <circle r={r} fill={color} />
        {label && <text y={-r - 6} className="particle-label" style={{ fill: color }}>{label}</text>}
      </g>
    </>
  );
}

function useTween(target: number, duration: number): number {
  const [value, setValue] = useState(target);
  const current = useRef(target);
  useEffect(() => {
    if (duration <= 0) { current.current = target; setValue(target); return; }
    const from = current.current;
    const start = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      current.current = from + (target - from) * smooth(t);
      setValue(current.current);
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, duration]);
  return value;
}

function gear(cx: number, cy: number, r: number, teeth = 10): string {
  const points: string[] = [];
  for (let i = 0; i < teeth * 2; i++) {
    const outer = i % 2 === 0;
    for (const offset of [-0.32, 0.32]) {
      const angle = ((i + 0.5 + offset) / (teeth * 2)) * Math.PI * 2;
      const radius = outer ? r : r * 0.78;
      points.push(`${cx + Math.cos(angle) * radius} ${cy + Math.sin(angle) * radius}`);
    }
  }
  return `M${points.join("L")}Z`;
}

// Layout in a 1000 × 490 viewBox.
const SOURCE = { x: 15, y: 120, w: 190, h: 320 };
const WORKER = { x: 290, y: 150, w: 200, h: 240 };
const DB = { cx: 640, top: 160, bottom: 380, rx: 78, ry: 18 };
const REPORT = { x: 760, y: 120, w: 225, h: 320 };
const BARS = { left: 782, right: 965, base: 395, height: 140 };
const QUEUE_Y = 70;

function sourcePoint(dates: string[], date: string | null): Point {
  const index = Math.max(0, date ? dates.indexOf(date) : 0);
  if (dates.length <= 6) {
    const gap = Math.min(54, 250 / dates.length);
    return { x: 172, y: 185 + index * gap };
  }
  return { x: 38 + (index % 6) * 28, y: 172 + Math.floor(index / 6) * 30 };
}

function barSlot(dates: string[], date: string | null) {
  const n = Math.max(dates.length, 1);
  const slot = (BARS.right - BARS.left) / n;
  const index = Math.max(0, date ? dates.indexOf(date) : 0);
  return { cx: BARS.left + slot * (index + 0.5), width: Math.max(3, Math.min(46, slot * 0.72)) };
}

const frameLabels = {
  monolith: [{ x: 280, w: 715, label: "one process · one release" }],
  modular: [{ x: 280, w: 715, label: "one process · one release" }],
  worker: [{ x: 280, w: 220, label: "worker process" }, { x: 548, w: 447, label: "report application" }],
  service: [{ x: 280, w: 450, label: "ingestion service · own release" }, { x: 752, w: 243, label: "report app" }],
} as const;

export function Stage({ scene, finalScene, event, beat, showFrames, show, context, watch, prompt, revealed, onReplay, onSkip }: {
  scene: Scene; finalScene: Scene; event?: TraceEvent; beat: number; showFrames: boolean; show: Show; context: string; watch: string; prompt: string;
  revealed: boolean; onReplay: () => void; onSkip: () => void;
}) {
  const { t, locale } = useI18n();
  const duration = Math.max(beat * 0.9, 1);
  const total = useTween(scene.total, beat ? duration : 0);
  const dates = scene.dates;
  const scale = Math.max(1, ...dates.map((date) => Math.max(finalScene.dayTotals[date] ?? 0, scene.dayTotals[date] ?? 0)));
  const queued = scene.jobs.filter((job) => job.status === "queued");
  const leased = scene.jobs.filter((job) => job.status === "leased");
  const busy = scene.permits > 0;
  const style = { "--beat": `${Math.max(beat, 1)}ms` } as CSSProperties;
  const seq = event?.sequence ?? 0;

  const effects: ReactNode[] = [];
  if (event && beat > 0) {
    const from = sourcePoint(dates, event.date);
    const bar = barSlot(dates, event.date);
    const barTop = BARS.base - BARS.height * ((scene.dayTotals[event.date ?? ""] ?? 0) / scale);
    switch (event.kind) {
      case "buffer_allocated":
        effects.push(<Particle key={`f${seq}`} from={from} to={{ x: WORKER.x + 30, y: 290 }} duration={duration}
          color="var(--m-blue)" label={Number(event.details.requested) === 0 ? "∅" : event.order_id ? `#${event.order_id}` : String(event.details.requested)} />);
        break;
      case "orders_saved":
        effects.push(<Particle key={`s${seq}`} from={{ x: WORKER.x + WORKER.w, y: 280 }} to={{ x: DB.cx - DB.rx + 8, y: 280 }}
          duration={duration * 0.45} bend={0.2} color="var(--m-teal)" />);
        if (scene.delta !== null) effects.push(<Particle key={`r${seq}`} from={{ x: DB.cx + DB.rx, y: 270 }} to={{ x: bar.cx, y: barTop }}
          duration={duration * 0.55} delay={duration * 0.45} bend={-0.3}
          color={scene.duplicate ? "var(--m-red)" : scene.delta === 0 ? "var(--m-green)" : "var(--m-yellow)"}
          label={scene.delta === 0 ? "+0" : `+${scene.delta}`} />);
        break;
      case "job_acknowledged":
        if (show.queue) effects.push(<Particle key={`a${seq}`} from={{ x: WORKER.x + 150, y: WORKER.y }} to={{ x: 410, y: QUEUE_Y + 20 }}
          duration={duration} color="var(--m-green)" label={t("done")} r={7} />);
        break;
      case "repair":
      case "empty_day_check":
        effects.push(<Particle key={`p${seq}`} from={{ x: bar.cx, y: BARS.base }} to={from} bend={0.18}
          duration={duration} color="var(--m-yellow)" label={t(event.kind === "repair" ? "replay" : "check")} r={7} />);
        break;
      case "contract_read":
        effects.push(<Particle key={`c${seq}`} from={{ x: DB.cx + DB.rx, y: 280 }} to={{ x: bar.cx, y: barTop }}
          duration={duration} color="var(--m-purple)" label={t("agreed format")} r={7} />);
        break;
    }
  }

  return (
    <div className="stage" style={style}>
      <div className="stage-tools">
        <button type="button" onClick={onReplay} disabled={!event && revealed}>{t("↺ Replay")}</button>
        <button type="button" onClick={onSkip} disabled={revealed}>{t("Skip ⏭")}</button>
      </div>
      <svg viewBox="0 0 1000 490" role="img" aria-label={t("Animated order flow: source, queue, worker, database and report") + (show.memory ? t(". Source: {selected} days selected. Memory: {used} of {budget} units used", { selected: scene.selected.size, used: scene.buffer, budget: scene.budget }) + (scene.overflow ? t("; {requested} requested units rejected", { requested: scene.overflow }) : "") : "")}>
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0L10 5L0 10z" fill="var(--m-dim)" />
          </marker>
        </defs>

        {showFrames && frameLabels[scene.topology].map((frame) => (
          <g key={`${scene.topology}-${frame.label}`} className="boundary">
            <rect x={frame.x} y={102} width={frame.w} height={352} rx={14} />
            <text x={frame.x + 12} y={474}>{t(frame.label)}</text>
          </g>
        ))}
        {showFrames && scene.topology === "modular" && (
          <rect className="boundary inner" x={WORKER.x - 4} y={WORKER.y - 18} width={WORKER.w + 8} height={WORKER.h + 26} rx={10} />
        )}

        {/* wires */}
        {show.queue && <>
          <path className="wire" d={`M120 ${QUEUE_Y}H150`} markerEnd="url(#arrow)" />
          <path className="wire" d={`M405 ${QUEUE_Y}Q440 ${QUEUE_Y} 440 ${WORKER.y - 6}`} markerEnd="url(#arrow)" />
        </>}
        <path className="wire" d={`M${SOURCE.x + SOURCE.w} 290H${WORKER.x - 6}`} markerEnd="url(#arrow)" />
        <path className="wire" d={`M${WORKER.x + WORKER.w} 280H${DB.cx - DB.rx - 6}`} markerEnd="url(#arrow)" />
        <path className="wire" d={`M${DB.cx + DB.rx} 280H${REPORT.x - 6}`} markerEnd="url(#arrow)" />
        {showFrames && scene.topology === "service" && (
          <g className="contract"><path d="M740 266L754 280L740 294L726 280Z" /><text x={740} y={318}>{t("format")}</text></g>
        )}

        {show.queue && <>
        {/* scheduler clock */}
        <g className={`clock ${event?.kind === "import_planned" || event?.kind === "scheduled_import" ? "pulse" : ""}`} key={`clk${event?.kind === "import_planned" ? seq : 0}`}>
          <circle cx={92} cy={QUEUE_Y} r={24} />
          <line x1={92} y1={QUEUE_Y} x2={92} y2={QUEUE_Y - 15} className="hand" />
          <line x1={92} y1={QUEUE_Y} x2={104} y2={QUEUE_Y} />
          <text x={92} y={QUEUE_Y - 34} className="node-label">{t("scheduler")}</text>
        </g>

        {/* queue */}
        <g className="queue">
          <rect x={155} y={QUEUE_Y - 20} width={250} height={40} rx={20} />
          <text x={280} y={QUEUE_Y - 30} className="node-label">{t("queue (to-do list)")}</text>
        </g>
        {scene.jobs.map((job) => {
          const q = queued.indexOf(job), l = leased.indexOf(job);
          const x = job.status === "queued" ? 380 - q * 38 : job.status === "leased" ? WORKER.x + 28 + l * 36 : 470;
          const y = job.status === "queued" ? QUEUE_Y : job.status === "leased" ? WORKER.y + 30 : QUEUE_Y - 4;
          const redelivered = event?.kind === "lease_expired" && event.job_id === job.id;
          return (
            <g key={job.id} className={`job ${job.status} ${redelivered ? "redelivered" : ""}`} style={{ transform: `translate(${x}px, ${y}px)` }}>
              <g className="job-pop"><rect x={-14} y={-14} width={28} height={28} rx={5} /><text y={5}>{job.id.replace("job-", "J")}</text></g>
            </g>
          );
        })}
        </>}

        {/* source */}
        <g className="panel">
          <rect x={SOURCE.x} y={SOURCE.y} width={SOURCE.w} height={SOURCE.h} rx={12} />
          <text x={SOURCE.x + SOURCE.w / 2} y={SOURCE.y + 30} className="node-label">{t("Shop A")}</text>
        </g>
        {dates.map((date) => {
          const p = sourcePoint(dates, date);
          const state = scene.emptyChecked.has(date) ? "empty" : scene.replaying === date ? "replay"
            : scene.missing === date ? "missing" : scene.selected.has(date) ? "selected" : scene.fetched.has(date) ? "fetched" : "idle";
          return (
            <g key={date} className={`day ${state}`}>
              {dates.length <= 6 ? <>
                <text x={SOURCE.x + 18} y={p.y + 6} className="day-label">{dayLabel(date, locale)}</text>
                <circle cx={p.x} cy={p.y} r={11} />
                {state === "empty" && <text x={p.x} y={p.y + 5} className="day-mark">0</text>}
                {state === "missing" && <text x={p.x} y={p.y + 6} className="day-mark">?</text>}
              </> : <rect x={p.x - 11} y={p.y - 11} width={22} height={22} rx={4} />}
            </g>
          );
        })}

        {scene.selected.size > 0 && (
          <text x={SOURCE.x + SOURCE.w / 2} y={SOURCE.y + SOURCE.h - 20} className="source-selection">
            {t(scene.selected.size === 1 ? "{count} day selected" : "{count} days selected", { count: scene.selected.size })}
          </text>
        )}

        {/* worker */}
        <g className={`worker ${busy ? "busy" : ""} ${scene.overflow ? "overflow" : ""}`}>
          <rect className="worker-frame" x={WORKER.x} y={WORKER.y} width={WORKER.w} height={WORKER.h} rx={14} />
          <text x={WORKER.x + WORKER.w / 2} y={WORKER.y - 10} className="node-label">
            {t(({ monolith: "application", modular: "import module", worker: "worker", service: "ingestion service" })[scene.topology])}
          </text>
          <path className="gear" d={gear(WORKER.x + WORKER.w / 2, 268, 34)} />
          <circle className="gear-hub" cx={WORKER.x + WORKER.w / 2} cy={268} r={10} />
          {show.permits && Array.from({ length: scene.permitLimit }, (_, k) => (
            <circle key={k} className={`permit ${k < scene.permits ? "lit" : ""}`} cx={WORKER.x + WORKER.w - 20 - k * 20} cy={WORKER.y + 20} r={6} />
          ))}
          {show.memory && <g role="meter" aria-label={t("Used memory")} aria-valuemin={0} aria-valuemax={scene.budget}
            aria-valuenow={scene.buffer} aria-valuetext={t("{used} of {budget} modeled memory units used", { used: scene.buffer, budget: scene.budget })}>
            <text x={WORKER.x + 20} y={WORKER.y + WORKER.h - 42} className="mini-label mem-usage">{t("{used} / {budget} used", { used: scene.buffer, budget: scene.budget })}</text>
            <rect className="mem-frame" x={WORKER.x + 20} y={WORKER.y + WORKER.h - 34} width={160} height={16} rx={3} />
            <rect className="mem-fill" x={WORKER.x + 20} y={WORKER.y + WORKER.h - 34}
              width={160 * Math.min(1, Math.max(0, scene.buffer / scene.budget))} height={16} rx={3} />
          </g>}
        </g>
        {scene.crashed && (
          <g className="crash" key={`x${seq}`}>
            <rect x={WORKER.x} y={WORKER.y} width={WORKER.w} height={WORKER.h} rx={14} />
            <path d="M425 96L455 126M455 96L425 126" />
            <text x={470} y={118}>{t("“done” lost")}</text>
          </g>
        )}

        {/* database */}
        <g className={`db ${event?.kind === "orders_saved" && scene.delta === 0 ? "idempotent" : ""}`} key={`db${event?.kind === "orders_saved" ? seq : 0}`}>
          <path d={`M${DB.cx - DB.rx} ${DB.top}V${DB.bottom}A${DB.rx} ${DB.ry} 0 0 0 ${DB.cx + DB.rx} ${DB.bottom}V${DB.top}`} />
          <ellipse cx={DB.cx} cy={DB.top} rx={DB.rx} ry={DB.ry} />
          <text x={DB.cx} y={DB.top - 30} className="node-label">{t("database")}</text>
        </g>
        {scene.chips.slice(-8).map((chip, index) => (
          <g key={chip.key} className={`chip ${chip.duplicate ? "duplicate" : ""}`} style={{ transform: `translate(${DB.cx}px, ${DB.bottom - 20 - index * 24}px)` }}>
            <g className="chip-pop"><rect x={-56} y={-10} width={112} height={20} rx={4} /><text y={5}>{t(chip.label)}</text></g>
          </g>
        ))}
        {scene.chips.length > 8 && <text x={DB.cx} y={DB.top + 34} className="mini-label center">{t("{count} rows", { count: scene.rows })}</text>}
        {show.policy && <text x={DB.cx} y={DB.bottom + 46} className={`policy ${scene.versioned ? "safe" : "naive"}`}>
          {t(scene.versioned ? "counts each order once" : "adds every delivery")}
        </text>}

        {/* report */}
        <g className={`panel report-panel ${scene.verified === true ? "verified" : scene.verified === false ? "failed" : ""}`}>
          <rect x={REPORT.x} y={REPORT.y} width={REPORT.w} height={REPORT.h} rx={12} />
          <text x={REPORT.x + REPORT.w / 2} y={REPORT.y - 10} className="node-label">{t("report")}</text>
        </g>
        <text x={REPORT.x + REPORT.w / 2} y={REPORT.y + 72} className={`big-total ${scene.duplicate ? "wrong" : ""}`} key={`t${scene.duplicate ? seq : 0}`}>
          {Math.round(total)}
        </text>
        <text x={REPORT.x + REPORT.w / 2} y={REPORT.y + 96} className="mini-label center">{t("total")}</text>
        <line x1={BARS.left - 6} x2={BARS.right + 6} y1={BARS.base} y2={BARS.base} className="axis" />
        {dates.map((date) => {
          const { cx, width } = barSlot(dates, date);
          const value = scene.dayTotals[date] ?? 0;
          const missing = scene.missing === date;
          return (
            <g key={date} className="bar-group">
              {missing && <g className="missing-slot">
                <rect x={cx - width / 2} y={BARS.base - BARS.height} width={width} height={BARS.height} rx={3} />
                <text x={cx} y={BARS.base - BARS.height / 2}>?</text>
              </g>}
              <rect className={`bar ${scene.duplicate && event?.date === date ? "wrong" : ""}`} x={cx - width / 2} y={BARS.base - BARS.height}
                width={width} height={BARS.height} rx={2} style={{ transform: `scaleY(${value / scale})` }} />
              {dates.length <= 6 && <>
                <text x={cx} y={BARS.base + 20} className="bar-label">{dayLabel(date, locale).replace(" ", " ")}</text>
                {(value > 0 || scene.dayTotals[date] === 0) && <text x={cx} y={BARS.base - BARS.height * value / scale - 8} className="bar-value">{value}</text>}
              </>}
            </g>
          );
        })}
        {scene.verified !== null && (
          <path key={`v${scene.verified}`} className={`verdict ${scene.verified ? "ok" : "bad"}`} pathLength={1}
            d={scene.verified ? "M820 250L860 290L935 205" : "M830 210L920 300M920 210L830 300"} />
        )}

        {scene.overflow > 0 && (
          <g className="overflow-burst" key={`o${seq}`}>
            <rect x={WORKER.x + 20} y={WORKER.y + WORKER.h + 2} width={160} height={8} rx={3} />
            <text x={WORKER.x + 20} y={WORKER.y + WORKER.h + 30}>{t("{requested} requested · rejected", { requested: scene.overflow })}</text>
          </g>
        )}
        {effects}
      </svg>
      {!event && revealed && <div className="stage-intro"><small className="intro-context">{t(context)}</small><em>{t("Watch for")}</em><p>{t(watch)}</p><strong>{t(prompt)}</strong><span>{t("Press")} <b>{t("Run experiment")}</b></span></div>}
    </div>
  );
}
