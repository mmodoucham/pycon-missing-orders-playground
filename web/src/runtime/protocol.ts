export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export type RuntimeRequest =
  | { kind: "load"; runId: string; configJson: string }
  | { kind: "step" | "run"; runId: string };

export type RuntimeResponse =
  | { kind: "ready"; runtimeVersion: string; pythonVersion: string }
  | { kind: "result"; runId: string; sequence: number; resultJson: string }
  | { kind: "error"; runId: string | null; sequence: number; message: string };

export function isJsonObject(
  data: JsonValue,
): data is { [key: string]: JsonValue } {
  return data !== null && typeof data === "object" && !Array.isArray(data);
}

export function isRuntimeRequest(data: JsonValue): data is JsonValue & RuntimeRequest {
  if (!isJsonObject(data) || typeof data.runId !== "string" || !data.runId) return false;
  if (data.kind === "load") return typeof data.configJson === "string" && data.configJson.length <= 4096;
  return data.kind === "step" || data.kind === "run";
}

export function isRuntimeResponse(data: JsonValue): data is JsonValue & RuntimeResponse {
  if (!isJsonObject(data)) return false;
  if (data.kind === "ready") {
    return typeof data.runtimeVersion === "string" && typeof data.pythonVersion === "string";
  }
  if (typeof data.sequence !== "number" || !Number.isInteger(data.sequence) || data.sequence < 0) {
    return false;
  }
  switch (data.kind) {
    case "result":
      return typeof data.runId === "string" && typeof data.resultJson === "string";
    case "error":
      return (data.runId === null || typeof data.runId === "string") && typeof data.message === "string";
    default:
      return false;
  }
}
