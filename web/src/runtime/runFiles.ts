import { parseConfig, type Config } from "../chapters/catalog";
import type { Snapshot, TraceEvent } from "./model";
import { isJsonObject, type JsonValue } from "./protocol";

const maxImportBytes = 4 * 1024 * 1024;
const storageKey = "missing-orders-lab-settings-v1";

export async function importRun(file: File): Promise<Config> {
  if (file.size > maxImportBytes) throw new Error("The run file must be 4 MiB or smaller.");
  let data: JsonValue;
  try {
    data = JSON.parse(await file.text());
  } catch {
    throw new Error("The run file must contain valid JSON.");
  }
  if (!isJsonObject(data) || data.schema_version !== 1) throw new Error("The run schema_version must be 1.");
  const unexpected = Object.keys(data).find((key) => !["schema_version", "release_id", "config", "result"].includes(key));
  if (unexpected) throw new Error(`Unrecognized run field: ${unexpected}.`);
  return parseConfig(data.config);
}

export function exportRun(releaseId: string, snapshot: Snapshot, trace: TraceEvent[]): void {
  const data = {
    schema_version: 1,
    release_id: releaseId,
    config: snapshot.config,
    result: { ...snapshot, events: trace },
  };
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `missing-orders-${snapshot.config.scenario_id}.json`;
  link.click();
  // Safari may start reading the Blob after the click returns.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function readSettings(releaseId: string): Config | undefined {
  try {
    const stored = localStorage.getItem(storageKey);
    const data: JsonValue = stored === null ? null : JSON.parse(stored);
    if (isJsonObject(data) && data.release_id === releaseId) return parseConfig(data.config);
  } catch {
    // Settings are optional when local storage is unavailable or corrupted.
  }
  return undefined;
}

export function saveSettings(releaseId: string, config: Config): void {
  try {
    localStorage.setItem(storageKey, JSON.stringify({ release_id: releaseId, config }));
  } catch {
    // The lab works without local storage.
  }
}
