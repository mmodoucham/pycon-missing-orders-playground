import type { ChapterId, Config } from "../chapters/catalog";
import type { Scene } from "./scene";

/** Which parts of the stage a chapter needs. Everything else stays hidden so the eye goes to one thing. */
export interface Show {
  queue: boolean;
  permits: boolean;
  memory: boolean;
  heap: boolean;
  policy: boolean;
}

export interface Lesson {
  /** One plain sentence that sets the scene before anything moves. */
  context: string;
  /** One plain sentence: what to look at before pressing Run. */
  watch: string;
  show: Show;
  /** One plain sentence shown when the animation ends. */
  takeaway: (scene: Scene, config: Config) => string;
}

const none: Show = { queue: false, permits: false, memory: false, heap: false, policy: false };

export const lessons: Record<ChapterId, Lesson> = {
  report: {
    context: "It’s 9 a.m. Last night’s import says it finished, but the sales report looks low.",
    watch: "Watch the report’s bars. The import says “done”, but one day never gets a bar.",
    show: none,
    takeaway: () => "The job finished, but it never checked one day. “Done” isn’t the same as “complete”.",
  },
  coverage: {
    context: "The report has a gap. Was it a quiet day with no sales, or a day nobody checked?",
    watch: "Two days look empty. One was never checked; the other really had zero sales.",
    show: none,
    takeaway: () => "Blank isn’t zero. Record which days you checked, then re-run the ones you didn’t.",
  },
  retry: {
    context: "Order #101 is worth 25. The worker saves it, then crashes before it can tell the queue it’s done.",
    watch: "Watch the report’s total. When the queue sends #101 again, does it count once or twice?",
    show: { ...none, queue: true, policy: true },
    takeaway: (_scene, config) => config.policy === "safe"
      ? "Saved by order ID, so the second delivery changed nothing. Same order, counted once."
      : "Each delivery was added again, so one order counted twice. Try “Count each order once”.",
  },
  memory: {
    context: "Before saving, the worker holds the orders it fetched in memory, and memory is limited.",
    watch: "Watch the memory grid. Fetching too many days at once won’t fit.",
    show: { ...none, queue: true, permits: true, memory: true, heap: true },
    takeaway: (scene) => scene.overflow
      ? "Too much at once: the import ran out of memory. Smaller chunks, or fewer imports at once, will fit."
      : "It fit. Small chunks keep each armful small, so the same memory goes further.",
  },
  recovery: {
    context: "Time to fix the report using the last three chapters, then prove it stays fixed.",
    watch: "Watch it fix things in order: save safely, fill the missing day, compare with the shop, then run again.",
    show: { ...none, queue: true, policy: true },
    takeaway: (scene) => scene.verified === false
      ? "The report still doesn’t match the shop."
      : "The report matches the shop, and it still does after the next night’s import.",
  },
  boundaries: {
    context: "The same import, placed in four different spots in a system. Where should it live?",
    watch: "Pick where the import code lives. The dashed boxes show what runs and ships together.",
    show: { ...none, queue: true },
    takeaway: (scene) => ({
      monolith: "One app: simple, but everything ships and fails together.",
      modular: "Still one app, with clearer edges inside it.",
      worker: "The import runs in its own process, but ships with the app.",
      service: "Its own service and its own releases. The report reads it through an agreed format.",
    })[scene.topology],
  },
};
