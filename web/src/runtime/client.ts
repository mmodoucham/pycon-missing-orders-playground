import type { Config } from "../chapters/catalog";
import { parseSnapshot, type Snapshot, type TraceEvent } from "./model";
import { isRuntimeResponse, type JsonValue, type RuntimeRequest, type RuntimeResponse } from "./protocol";

export interface RuntimeState {
  runtime: "loading" | "ready" | "unavailable";
  pythonVersion?: string;
  play: "idle" | "step" | "running" | "pausing" | "paused";
  snapshot?: Snapshot;
  trace: TraceEvent[];
  error?: string;
}

const empty: RuntimeState = { runtime: "loading", play: "idle", trace: [] };

export class RuntimeClient {
  private worker?: Worker;
  private startupTimer?: number;
  private batchTimer?: number;
  private activeRunId?: string;
  private nextRunId = 0;
  private pending?: RuntimeRequest["kind"];
  private state = empty;

  constructor(private readonly onChange: (state: RuntimeState) => void) {}

  private update(patch: Partial<RuntimeState>): void {
    this.state = { ...this.state, ...patch };
    this.onChange(this.state);
  }

  reset(): void {
    this.dispose();
    this.state = empty;
    this.onChange(this.state);
    try {
      const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      this.worker = worker;
      this.startupTimer = window.setTimeout(() => {
        if (this.worker === worker) this.failStartup("The download timed out.");
      }, 30_000);
      worker.onerror = (event) => {
        if (this.worker === worker) this.failStartup(event.message || "The Python worker stopped.");
      };
      worker.onmessage = (event: MessageEvent<JsonValue>) => {
        if (this.worker !== worker) return;
        if (!isRuntimeResponse(event.data)) {
          this.failStartup("The Python worker returned an invalid message.");
          return;
        }
        this.receive(event.data);
      };
    } catch (error) {
      this.failStartup(error instanceof Error ? error.message : String(error));
    }
  }

  private failStartup(message: string): void {
    this.dispose();
    this.update({ runtime: "unavailable", play: "idle", error: `Python could not start. ${message}` });
  }

  dispose(): void {
    this.worker?.terminate();
    this.worker = undefined;
    window.clearTimeout(this.startupTimer);
    this.forgetRun();
  }

  private forgetRun(): void {
    window.clearTimeout(this.batchTimer);
    this.activeRunId = undefined;
    this.pending = undefined;
  }

  clearRun(): void {
    this.forgetRun();
    this.update({ play: "idle", snapshot: undefined, trace: [],
      error: this.state.runtime === "unavailable" ? this.state.error : undefined });
  }

  play(config: Config, mode: "step" | "running"): void {
    if (this.state.runtime !== "ready" || this.pending ||
        this.state.play === "running" || this.state.play === "pausing") return;
    if (this.activeRunId && this.state.snapshot?.outcome === "running") {
      this.update({ play: mode });
      this.continue();
      return;
    }
    this.activeRunId = String(++this.nextRunId);
    this.update({ play: mode, snapshot: undefined, trace: [], error: undefined });
    this.send({ kind: "load", runId: this.activeRunId, configJson: JSON.stringify(config) });
  }

  pause(): void {
    if (this.state.play !== "running") return;
    window.clearTimeout(this.batchTimer);
    this.update({ play: this.pending ? "pausing" : "paused" });
  }

  private send(request: RuntimeRequest): void {
    const worker = this.worker;
    if (!worker) return;
    this.pending = request.kind;
    try {
      worker.postMessage(request);
    } catch (error) {
      this.failStartup(error instanceof Error ? error.message : String(error));
    }
  }

  private continue(): void {
    const runId = this.activeRunId;
    if (!runId || this.pending) return;
    if (this.state.play === "step") {
      this.send({ kind: "step", runId });
    } else if (this.state.play === "running") {
      // Yield between bounded requests so Pause can cancel the next batch.
      this.batchTimer = window.setTimeout(() => {
        if (this.activeRunId === runId && this.state.play === "running") this.send({ kind: "run", runId });
      }, 48);
    }
  }

  private receive(message: RuntimeResponse): void {
    if (message.kind === "ready") {
      window.clearTimeout(this.startupTimer);
      this.update({ runtime: "ready", pythonVersion: message.pythonVersion });
      return;
    }
    if (message.kind === "error" && message.runId === null) {
      this.failStartup(message.message);
      return;
    }
    if (message.runId !== this.activeRunId || !this.pending) return;
    const previousRequest = this.pending;
    this.pending = undefined;
    if (message.kind === "error") {
      this.forgetRun();
      this.update({ play: "idle", error: message.message });
      return;
    }
    try {
      const snapshot = parseSnapshot(message.resultJson);
      const trace = [...this.state.trace, ...snapshot.events];
      if (message.sequence !== trace.length || trace.length > 5000 ||
          snapshot.events.some((event, index) => event.sequence !== this.state.trace.length + index + 1)) {
        throw new Error("Python returned an out-of-order event batch.");
      }
      const play = snapshot.outcome !== "running" ? "idle"
        : this.state.play === "pausing" || previousRequest === "step" ? "paused" : this.state.play;
      this.update({ snapshot, trace, play });
      this.continue();
    } catch (error) {
      this.forgetRun();
      this.update({ play: "idle", error: error instanceof Error ? error.message : String(error) });
    }
  }
}
