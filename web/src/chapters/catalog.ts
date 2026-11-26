import scenarioCatalog from "../../../scenarios/catalog.json";
import { isJsonObject, type JsonValue } from "../runtime/protocol";

export type ChapterId = "report" | "boundaries" | "memory" | "coverage" | "retry" | "recovery";
export type Topology = "monolith" | "modular" | "worker" | "service";
export type Policy = "naive" | "safe";
export type Fixture = "default" | "memory" | "memory-concurrent" | "busy-day";

export interface Config {
  scenario_id: ChapterId;
  schema_version?: 1;
  chunk_days?: number;
  concurrency?: number;
  memory_budget?: number;
  policy?: Policy;
  topology?: Topology;
  fixture?: Fixture;
}

export interface SourceRef {
  path: string;
  function: string;
}

interface ChapterStory {
  title: string;
  body: string;
  prompt: string;
  sources: SourceRef[];
}

const source = (file: string, name: string): SourceRef => ({
  path: `src/smallteams/${file}.py`,
  function: name,
});

const stories: Record<ChapterId, ChapterStory> = {
  report: {
    title: "The missing report",
    body: "It’s 9 a.m. and the sales report is short. The daily sync says it finished. Follow Shop A’s order 101 from the source to the report and look for the date nobody checked.",
    prompt: "Which date is missing from the report?",
    sources: [source("fixtures", "_validate_fixture"), source("reporting", "rebuild_totals")],
  },
  boundaries: {
    title: "Find the boundary",
    body: "Follow the same order through four ways to organize the import. Then move one shop to ingestion, read through its contract, and wait for the in-flight work before rolling back.",
    prompt: "Choose where the import runs. Watch what changes about execution, ownership, and releases.",
    sources: [source("topology", "route_for"), source("contracts", "Order")],
  },
  memory: {
    title: "The oversized import",
    body: "The importer holds fetched orders in memory before writing them. Try loading all 30 days at once, then change the chunk size and see how far the same budget goes.",
    prompt: "Smaller chunks reduce each buffer. Overlapping imports share the process budget.",
    sources: [source("importer", "chunk_dates"), source("scheduler", "_transition")],
  },
  coverage: {
    title: "The missing day",
    body: "The first and third days were checked. Replay the missing date, then compare it with a separate date the source confirms has zero orders.",
    prompt: "Step to see the partial report before repair, or run through to see the completed report.",
    sources: [source("coverage", "coverage_status"), source("scenarios", "enact")],
  },
  retry: {
    title: "The repeated order",
    body: "Shop A’s order 101 is worth 25 units. The worker saves it and loses the acknowledgement. The queue delivers the same order again.",
    prompt: "Can the same delivery be processed again without changing the report?",
    sources: [source("persistence", "apply_order"), source("reporting", "rebuild_totals")],
  },
  recovery: {
    title: "Illustrative recovery",
    body: "Switch to versioned writes, replay the missing date, and reconcile the report against the synthetic source. Then run the next scheduled import to see if the report stays correct.",
    prompt: "Verify the order count, totals, and checked dates after both imports.",
    sources: [source("recovery", "reconcile"), source("scenarios", "enact")],
  },
};

export function isChapterId(value: JsonValue): value is ChapterId {
  return typeof value === "string" && Object.hasOwn(stories, value);
}

const limits = scenarioCatalog.limits;
export const numericSettings = [
  { key: "chunk_days", label: "Days per chunk", min: limits.chunk_days[0], max: limits.chunk_days[1] },
  { key: "concurrency", label: "Active fetches", min: limits.concurrency[0], max: limits.concurrency[1] },
  { key: "memory_budget", label: "Modeled memory budget", min: limits.memory_budget[0], max: limits.memory_budget[1] },
] as const;

export function parseConfig(value: JsonValue): Config {
  if (!isJsonObject(value) || !isChapterId(value.scenario_id)) {
    throw new Error("scenario_id must identify one of the six chapters.");
  }
  const allowed = ["scenario_id", "schema_version", "policy", "topology", "fixture", ...numericSettings.map(({ key }) => key)];
  const unexpected = Object.keys(value).find((key) => !allowed.includes(key));
  if (unexpected) throw new Error(`Unrecognized config field: ${unexpected}.`);
  const config: Config = { scenario_id: value.scenario_id };
  if ("schema_version" in value && value.schema_version !== 1) throw new Error("schema_version must be 1.");
  if (value.schema_version === 1) config.schema_version = 1;
  for (const { key, min, max } of numericSettings) {
    if (!(key in value)) continue;
    const number = value[key];
    if (typeof number !== "number" || !Number.isInteger(number) || number < min || number > max) {
      throw new Error(`${key} must be an integer from ${min} to ${max}.`);
    }
    config[key] = number;
  }
  if ("policy" in value) {
    if (value.policy !== "safe" && value.policy !== "naive") throw new Error("policy must be safe or naive.");
    config.policy = value.policy;
  }
  if ("topology" in value) {
    if (value.topology !== "monolith" && value.topology !== "modular" && value.topology !== "worker" && value.topology !== "service") {
      throw new Error("topology must be monolith, modular, worker, or service.");
    }
    config.topology = value.topology;
  }
  if ("fixture" in value) {
    const fixture = value.fixture;
    if (config.scenario_id === "memory") {
      if (fixture !== "memory" && fixture !== "memory-concurrent" && fixture !== "busy-day") {
        throw new Error("fixture must be memory, memory-concurrent, or busy-day.");
      }
    } else if (fixture !== "default") {
      throw new Error("fixture must be default for this chapter.");
    }
    config.fixture = fixture;
  }
  return config;
}

/** Teaching order: symptoms first (missing data, double counting), then load, the fix, and finally architecture. */
const chapterOrder: ChapterId[] = ["report", "coverage", "retry", "memory", "recovery", "boundaries"];

/** Plain-language button names; the catalog keeps the technical titles for the CLI and docs. */
const presetTitles: Record<string, string> = {
  monolith: "Inside the app",
  modular: "Separate module",
  worker: "Background worker",
  service: "Separate service",
  "single-buffer": "All 30 days at once",
  daily: "One day at a time",
  overlap: "Two imports at once",
  "busy-day": "One busy day",
  naive: "Add every delivery",
  safe: "Count each order once",
};

const rank = (entry: { config: { scenario_id: string } }) => chapterOrder.indexOf(entry.config.scenario_id as ChapterId);

export const chapters = [...scenarioCatalog.scenarios].sort((a, b) => rank(a) - rank(b)).map((entry) => {
  const config = parseConfig(Object.fromEntries(Object.entries(entry.config)));
  const presets = entry.presets.map((preset) => ({
    id: preset.id,
    title: presetTitles[preset.id] ?? preset.title,
    config: parseConfig(Object.fromEntries(Object.entries(preset.config))),
  }));
  // This lesson begins with accumulation so the prediction has one fixed experiment.
  const firstConfig = config.scenario_id === "retry" ? { ...config, policy: "naive" as const } : config;
  return { ...stories[config.scenario_id], id: config.scenario_id, config: firstConfig, presets };
});

export function localCommand(config: Config): string {
  const options = ["policy", "topology", "fixture", ...numericSettings.map(({ key }) => key)] as const;
  const args = options.flatMap((key) => config[key] === undefined ? [] : [
    `--${key.replaceAll("_", "-")}`, String(config[key]),
  ]);
  return ["uv run python -m smallteams run", config.scenario_id, ...args].join(" ");
}

export type Chapter = (typeof chapters)[number];

export function chapterById(id: ChapterId): Chapter {
  return chapters.find((chapter) => chapter.id === id) ?? chapters[0];
}
