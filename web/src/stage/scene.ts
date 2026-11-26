import type { Locale, Translator } from "../i18n";
import type { Config, Topology } from "../chapters/catalog";
import type { TraceEvent } from "../runtime/model";

export type JobStatus = "queued" | "leased" | "done";

export interface Chip { key: number; label: string; duplicate: boolean }

/** One live allocation in the modeled heap: which job holds how many units of what. */
export interface Allocation { job: string; units: number; label: string; key: number }

/** Everything the animated stage draws, folded from the first `count` trace events. */
export interface Scene {
  dates: string[];
  fetched: Set<string>;
  selected: Set<string>;
  dayTotals: Record<string, number>;
  total: number;
  chips: Chip[];
  rows: number;
  missing: string | null;
  replaying: string | null;
  emptyChecked: Set<string>;
  jobs: { id: string; status: JobStatus }[];
  permits: number;
  permitLimit: number;
  buffer: number;
  heap: Allocation[];
  peak: number;
  tick: number;
  budget: number;
  overflow: number;
  crashed: boolean;
  topology: Topology;
  topologyNote: string | null;
  versioned: boolean;
  verified: boolean | null;
  /** Report units added by the current event: positive, zero (idempotent re-save) or null. */
  delta: number | null;
  duplicate: boolean;
}

const defaultDates: Partial<Record<Config["scenario_id"], string[]>> = {
  report: ["2026-11-01", "2026-11-02", "2026-11-03"],
  coverage: ["2026-11-01", "2026-11-02", "2026-11-03"],
  recovery: ["2026-11-01", "2026-11-02", "2026-11-03"],
};

export function sceneDates(config: Config, expected: string[] | undefined, trace: TraceEvent[]): string[] {
  // Match the fixed Python memory fixtures even before the first snapshot arrives.
  const fallback = config.scenario_id === "memory" && config.fixture !== "busy-day"
    ? Array.from({ length: 30 }, (_, index) => `2026-11-${String(index + 1).padStart(2, "0")}`)
    : defaultDates[config.scenario_id] ?? ["2026-11-01"];
  const dates = new Set(expected?.length ? expected : fallback);
  for (const event of trace) if (event.date) dates.add(event.date);
  return [...dates].sort();
}

const number = (value: unknown, fallback = 0) => typeof value === "number" ? value : fallback;

export function fold(config: Config, dates: string[], trace: TraceEvent[], count: number): Scene {
  const scene: Scene = {
    dates, fetched: new Set(), selected: new Set(), dayTotals: {}, total: 0, chips: [], rows: 0, missing: null, replaying: null,
    emptyChecked: new Set(), jobs: [], permits: 0, permitLimit: 1, buffer: 0, heap: [], peak: 0, tick: 0, budget: config.memory_budget ?? 100,
    overflow: 0, crashed: false, topology: config.topology ?? "worker", topologyNote: null,
    versioned: config.policy !== "naive", verified: null, delta: null, duplicate: false,
  };
  const selectedByJob = new Map<string, string[]>();
  const requestedDates = (event: TraceEvent): string[] => {
    if (!event.date) return [];
    if (config.scenario_id !== "memory") return [event.date];
    const start = dates.indexOf(event.date);
    const defaultChunk = config.fixture === "memory-concurrent" || config.fixture === "busy-day" ? 1 : 30;
    return start < 0 ? [] : dates.slice(start, start + (config.chunk_days ?? defaultChunk));
  };
  const savedOrders = new Set<string>();
  const job = (id: string | null) => scene.jobs.find((item) => item.id === id);

  for (const event of trace.slice(0, count)) {
    const d = event.details;
    scene.delta = null;
    scene.duplicate = false;
    scene.tick = event.tick;
    if (event.kind !== "worker_restarted") scene.crashed = false;
    switch (event.kind) {
      case "topology_selected":
        scene.topology = (d.topology as Topology | undefined) ?? scene.topology;
        scene.topologyNote = event.explanation;
        break;
      case "route_cutover":
      case "route_rolled_back":
        scene.topology = d.route === "service" ? "service" : "worker";
        break;
      case "job_queued":
        if (event.job_id && !job(event.job_id)) scene.jobs.push({ id: event.job_id, status: "queued" });
        break;
      case "permit_acquired": {
        const item = job(event.job_id);
        if (item) item.status = "leased";
        scene.permits = number(d.permits, scene.permits + 1);
        scene.permitLimit = Math.max(scene.permitLimit, number(d.limit, 1));
        if (config.scenario_id === "memory") {
          selectedByJob.set(event.job_id ?? "inline", requestedDates(event));
          scene.selected = new Set([...selectedByJob.values()].flat());
        } else if (event.date) scene.fetched.add(event.date);
        break;
      }
      case "buffer_allocated":
        scene.budget = number(d.budget, scene.budget);
        scene.buffer = number(d.used, scene.buffer);
        scene.heap = scene.heap.filter((item) => item.job !== (event.job_id ?? ""));
        if (number(d.requested) > 0) scene.heap.push({
          job: event.job_id ?? "inline", units: number(d.requested), key: event.sequence,
          label: event.order_id ? `#${event.order_id}` : event.date ? dayLabel(event.date) : "orders",
        });
        scene.peak = Math.max(scene.peak, scene.buffer);
        for (const date of requestedDates(event)) scene.fetched.add(date);
        break;
      case "allocation_failed":
        scene.budget = number(d.budget, scene.budget);
        scene.overflow = number(d.requested);
        break;
      case "orders_saved": {
        const total = number(d.total, scene.total);
        const delta = total - scene.total;
        const saved = number(d.count);
        const seen = event.order_id !== null && savedOrders.has(event.order_id);
        scene.delta = saved > 0 ? delta : null;
        scene.duplicate = seen && delta > 0;
        if (event.date && delta !== 0) scene.dayTotals[event.date] = (scene.dayTotals[event.date] ?? 0) + delta;
        if (event.date && saved === 0) scene.dayTotals[event.date] ??= 0;
        scene.total = total;
        if (saved > 0 && (!seen || delta > 0)) {
          scene.rows += saved;
          scene.chips.push({
            key: event.sequence,
            label: event.order_id ? `#${event.order_id}` : `${saved} orders`,
            duplicate: scene.duplicate,
          });
        }
        if (event.order_id) savedOrders.add(event.order_id);
        if (scene.missing === event.date) scene.missing = null;
        break;
      }
      case "permit_released":
        selectedByJob.delete(event.job_id ?? "inline");
        scene.selected = new Set([...selectedByJob.values()].flat());
        scene.permits = number(d.permits, Math.max(0, scene.permits - 1));
        scene.heap = scene.permits === 0 ? [] : scene.heap.filter((item) => item.job !== event.job_id);
        scene.buffer = scene.heap.reduce((sum, item) => sum + item.units, 0);
        break;
      case "worker_restarted":
        selectedByJob.clear();
        scene.selected = new Set();
        scene.crashed = true;
        scene.buffer = 0;
        scene.heap = [];
        scene.permits = 0;
        break;
      case "lease_expired": {
        const item = job(event.job_id);
        if (item) item.status = "queued";
        break;
      }
      case "job_acknowledged": {
        const item = job(event.job_id);
        if (item) item.status = "done";
        break;
      }
      case "partial_report":
        scene.missing = event.date;
        break;
      case "repair":
      case "gap_replayed":
        scene.replaying = event.kind === "repair" ? event.date : null;
        break;
      case "empty_day_checked":
        if (event.date) scene.emptyChecked.add(event.date);
        break;
      case "policy_selected":
        scene.versioned = d.policy === "safe";
        break;
      case "totals_rebuilt":
        scene.total = number(d.total, scene.total);
        break;
      case "report_reconciled":
      case "scheduled_import_verified":
        scene.verified = d.matches === true;
        break;
    }
  }
  return scene;
}

const dayFormats = {
  en: new Intl.DateTimeFormat("en-US", { month: "short", day: "2-digit", timeZone: "UTC" }),
  fr: new Intl.DateTimeFormat("fr-FR", { month: "short", day: "2-digit", timeZone: "UTC" }),
};
export const dayLabel = (date: string, locale: Locale = "en") => dayFormats[locale].format(new Date(`${date}T00:00:00Z`));

const english: Translator = (message, values = {}) => message.replace(/\{(\w+)\}/g, (placeholder: string, key: string) => String(values[key] ?? placeholder));

/** A short spoken-style caption for one beat of the animation. */
export function caption(event: TraceEvent | undefined, scene: Scene, t: Translator = english, locale: Locale = "en"): string {
  if (!event) return "";
  const d = event.details;
  switch (event.kind) {
    case "topology_selected": return t(({
      monolith: "One application does everything",
      modular: "Same process, separate module",
      worker: "A background worker does the import",
      service: "A separate service owns the import",
    } as const)[scene.topology]);
    case "import_planned": return t("Night time: the import is scheduled");
    case "inline_started": return t("The import runs inside the app");
    case "job_queued": return t("A job goes on the to-do list");
    case "permit_acquired": return t(Number(d.delivery) > 1 ? "The same job, sent again" : "The worker picks up the job");
    case "buffer_allocated": return Number(d.requested) === 0 ? t("Fetch… nothing there")
      : event.order_id ? t("Order {order} is loaded into memory", { order: event.order_id }) : t("{units} units loaded into memory", { units: String(d.requested) });
    case "allocation_failed": return t("Needs {requested} memory, but only {budget} is available. Out of memory!", { requested: String(d.requested), budget: String(d.budget) });
    case "orders_saved":
      if (scene.delta === null) return t("Saved: zero orders");
      if (scene.duplicate) return t("Saved again: +{delta}, counted twice", { delta: scene.delta });
      if (scene.delta === 0) return t("Saved again: no change");
      return t("Saved: +{delta}", { delta: scene.delta });
    case "permit_released": return t("Memory freed");
    case "job_acknowledged": return t("The worker tells the queue: done ✓");
    case "worker_restarted": return t("Crash! The order was saved, but the worker never said “done”");
    case "lease_expired": return t("The queue never heard “done”, so it sends the job again");
    case "partial_report": return t("{day} was never checked, so it’s missing", { day: event.date ? dayLabel(event.date, locale) : t("One day") });
    case "repair": return t("Go back and fetch {day}", { day: event.date ? dayLabel(event.date, locale) : t("the missing day") });
    case "gap_replayed": return t("Missing day filled in");
    case "empty_day_check": return t("Is {day} really empty?", { day: event.date ? dayLabel(event.date, locale) : t("this day") });
    case "empty_day_checked": return t("Checked: really zero sales");
    case "policy_selected": return t(d.policy === "safe" ? "Switch to: count each order once" : "Mode: add every delivery");
    case "totals_rebuilt": return t("Recount the totals from the saved orders");
    case "report_reconciled": return t(d.matches === true ? "The shop and the report agree ✓" : "The shop and the report disagree ✗");
    case "scheduled_import": return t("Next night: the import runs again");
    case "scheduled_import_verified": return t(d.matches === true ? "Still correct ✓" : "Wrong again ✗");
    case "route_cutover": return t("Shop A’s import moves to the separate service");
    case "service_import": return t("The import goes through the service");
    case "rollback_waiting": return t("Wait for the running job to finish…");
    case "contract_read": return t("The report reads the data in an agreed format");
    case "route_rolled_back": return t("Switch back to the old setup");
    default: return t(event.kind.replaceAll("_", " "));
  }
}
