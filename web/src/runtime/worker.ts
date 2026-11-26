import type { loadPyodide, PyodideInterface } from "pyodide";
import {
  isJsonObject,
  isRuntimeRequest,
  type JsonValue,
  type RuntimeRequest,
  type RuntimeResponse,
} from "./protocol";

const worker = self as typeof self & DedicatedWorkerGlobalScope;
const baseUrl = new URL(import.meta.env.BASE_URL, self.location.origin);

let runtime: PyodideInterface | undefined;
let runId: string | undefined;
let sequence = 0;

function post(message: RuntimeResponse): void {
  worker.postMessage(message);
}

async function fetchAsset(
  url: URL,
  method = "GET",
  cache: RequestCache = method === "HEAD" ? "no-store" : "default",
  integrity?: string,
): Promise<Response> {
  const response = await fetch(url, { method, cache, integrity });
  if (!response.ok) {
    throw new Error(`Could not load ${url.pathname} (HTTP ${response.status}).`);
  }
  return response;
}

async function start(): Promise<void> {
  const response = await fetchAsset(new URL("runtime/manifest.json", baseUrl), "GET", "no-cache", __LAB_RUNTIME_INTEGRITY__)
    .catch(() => { throw new Error("Invalid Python runtime manifest or failed download. Reload the page and try again."); });
  const manifest: JsonValue = await response.json();
  if (
    !isJsonObject(manifest) ||
    manifest.schemaVersion !== 1 ||
    typeof manifest.runtimeVersion !== "string" ||
    !/^\d+\.\d+\.\d+$/.test(manifest.runtimeVersion) ||
    manifest.runtimePath !== `runtime/${manifest.runtimeVersion}/` ||
    typeof manifest.pythonVersion !== "string" ||
    typeof manifest.corePath !== "string" ||
    !/^core\/python-[0-9a-f]{64}\.zip$/.test(manifest.corePath)
  ) {
    throw new Error("Invalid Python runtime manifest.");
  }

  const indexUrl = new URL(manifest.runtimePath, baseUrl);
  const moduleUrl = new URL("pyodide.mjs", indexUrl).href;
  // Pyodide 0.27.7 can leave startup pending when Wasm loading fails.
  const [module, wasm]: [{ loadPyodide: typeof loadPyodide }, Response] =
    await Promise.all([
      import(/* @vite-ignore */ moduleUrl),
      fetchAsset(new URL("pyodide.asm.wasm", indexUrl), "HEAD"),
    ]);
  if (wasm.headers.get("content-type")?.split(";")[0] !== "application/wasm") {
    throw new Error("The Python WebAssembly file requires the application/wasm MIME type.");
  }

  const [python, core] = await Promise.all([
    module.loadPyodide({ indexURL: indexUrl.href }),
    fetchAsset(new URL(manifest.corePath, baseUrl), "GET", "default", __LAB_CORE_INTEGRITY__)
      .then((asset) => asset.arrayBuffer())
      .catch(() => { throw new Error("Could not verify this release’s Python core. Reload the page and try again."); }),
  ]);
  python.FS.writeFile("/lab-python.zip", new Uint8Array(core));
  python.runPython(
    "import sys\nsys.path.insert(0, '/lab-python.zip')\nfrom smallteams.engine import start_json, advance_json",
  );
  const pythonVersion: string = python.runPython(
    "'.'.join(map(str, sys.version_info[:3]))",
  );
  if (pythonVersion !== manifest.pythonVersion) {
    throw new Error(`Python ${pythonVersion} does not match the runtime manifest.`);
  }

  runtime = python;
  post({ kind: "ready", runtimeVersion: manifest.runtimeVersion, pythonVersion });
}

function execute(python: PyodideInterface, request: RuntimeRequest): string {
  let result: JsonValue;
  if (request.kind === "load") {
    runId = request.runId;
    sequence = 0;
    python.globals.set("config_json", request.configJson);
    try {
      result = python.runPython("start_json(config_json)");
    } finally {
      python.globals.delete("config_json");
    }
  } else {
    result = python.runPython(request.kind === "step" ? "advance_json(1)" : "advance_json(50)");
  }
  if (typeof result !== "string") {
    throw new Error("Python returned a result outside the JSON bridge.");
  }
  return result;
}

worker.onmessage = (event: MessageEvent<JsonValue>) => {
  const request = event.data;
  if (!isRuntimeRequest(request)) {
    post({ kind: "error", runId: null, sequence, message: "Invalid Python run request." });
    return;
  }
  if (request.kind !== "load" && request.runId !== runId) return;
  try {
    if (!runtime) throw new Error("Python is still loading.");
    const resultJson = execute(runtime, request);
    const payload: JsonValue = JSON.parse(resultJson);
    if (!isJsonObject(payload) || !Array.isArray(payload.events) || payload.events.length > 50) {
      throw new Error("Invalid event batch from Python.");
    }
    sequence += payload.events.length;
    post({ kind: "result", runId: request.runId, sequence, resultJson });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    post({ kind: "error", runId: request.runId, sequence, message });
  }
};

start().catch((error: Error | JsonValue) => {
  const message = error instanceof Error ? error.message : String(error);
  post({ kind: "error", runId: null, sequence: 0, message });
});
