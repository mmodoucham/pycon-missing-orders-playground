import { parseConfig, type Config } from "../chapters/catalog";
import { isJsonObject, type JsonValue } from "./protocol";

type Detail = string | number | boolean;

export interface TraceEvent {
  sequence: number;
  tick: number;
  kind: string;
  component: string;
  shop_id: string | null;
  order_id: string | null;
  date: string | null;
  job_id: string | null;
  explanation: string;
  details: Record<string, Detail>;
}

interface Job {
  job_id: string;
  shop_id: string;
  route: string;
  status: string;
}

export interface Snapshot {
  schema_version: 1;
  config: Config;
  outcome: "running" | "complete" | "failed";
  reason: string | null;
  tick: number;
  report: {
    total: number;
    order_count: number;
    totals: Record<string, number>;
    shop_order_counts: Record<string, number>;
  };
  coverage: { expected: string[]; checked: string[]; missing: string[]; complete: boolean };
  resources: { memory_used: number; memory_peak: number; permits_used: number };
  queue: Job[];
  events: TraceEvent[];
}

const invalid = () => new Error("Invalid simulation response from Python.");

function object(value: JsonValue): Record<string, JsonValue> {
  if (!isJsonObject(value)) throw invalid();
  return value;
}

function array(value: JsonValue): JsonValue[] {
  if (!Array.isArray(value)) throw invalid();
  return value;
}

function string(value: JsonValue): string {
  if (typeof value !== "string") throw invalid();
  return value;
}

function optionalString(value: JsonValue): string | null {
  return value === null ? null : string(value);
}

function integer(value: JsonValue): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value)) throw invalid();
  return value;
}

function boolean(value: JsonValue): boolean {
  if (typeof value !== "boolean") throw invalid();
  return value;
}

function details(value: JsonValue): Record<string, Detail> {
  return Object.fromEntries(Object.entries(object(value)).map(([key, item]) => {
    const detail = typeof item === "number" ? integer(item) : item;
    if (typeof detail !== "number" && typeof detail !== "string" && typeof detail !== "boolean") throw invalid();
    return [key, detail];
  }));
}

function totals(value: JsonValue): Record<string, number> {
  return Object.fromEntries(Object.entries(object(value)).map(([key, item]) => [key, integer(item)]));
}

function event(value: JsonValue): TraceEvent {
  const item = object(value);
  return {
    sequence: integer(item.sequence),
    tick: integer(item.tick),
    kind: string(item.kind),
    component: string(item.component),
    shop_id: optionalString(item.shop_id),
    order_id: optionalString(item.order_id),
    date: optionalString(item.date),
    job_id: optionalString(item.job_id),
    explanation: string(item.explanation),
    details: details(item.details),
  };
}

export function parseSnapshot(raw: string): Snapshot {
  const data = object(JSON.parse(raw));
  if (data.schema_version !== 1 || (data.outcome !== "running" && data.outcome !== "complete" && data.outcome !== "failed")) {
    throw invalid();
  }
  const report = object(data.report);
  const coverage = object(data.coverage);
  const resources = object(data.resources);
  const events = array(data.events);
  if (events.length > 50) throw invalid();
  return {
    schema_version: 1,
    config: parseConfig(data.config),
    outcome: data.outcome,
    reason: optionalString(data.reason),
    tick: integer(data.tick),
    report: {
      total: integer(report.total),
      order_count: integer(report.order_count),
      totals: totals(report.totals),
      shop_order_counts: totals(report.shop_order_counts),
    },
    coverage: {
      expected: array(coverage.expected).map(string),
      checked: array(coverage.checked).map(string),
      missing: array(coverage.missing).map(string),
      complete: boolean(coverage.complete),
    },
    resources: {
      memory_used: integer(resources.memory_used),
      memory_peak: integer(resources.memory_peak),
      permits_used: integer(resources.permits_used),
    },
    queue: array(data.queue).map((value) => {
      const job = object(value);
      return {
        job_id: string(job.job_id),
        shop_id: string(job.shop_id),
        route: string(job.route),
        status: string(job.status),
      };
    }),
    events: events.map(event),
  };
}
