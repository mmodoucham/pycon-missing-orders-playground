import { expect, test } from "@playwright/test";
import { caption, dayLabel, fold } from "../src/stage/scene";
import { translate } from "../src/i18n/translate";
import type { TraceEvent } from "../src/runtime/model";

const event = (kind: string, details: TraceEvent["details"] = {}): TraceEvent => ({
  sequence: 1, tick: 1, kind, component: "worker", shop_id: "shop-a", order_id: null,
  date: "2026-11-02", job_id: "job-1", explanation: "", details,
});
const french = (message: string, values?: Readonly<Record<string, string | number>>) => translate(message, "fr", values);

test("French captions preserve the oversized import quantities and English default", () => {
  const scene = fold({ scenario_id: "memory" }, ["2026-11-02"], [], 0);
  const failure = event("allocation_failed", { requested: 300, budget: 100 });
  expect(caption(failure, scene, french, "fr")).toBe("Il faut 300 unités de mémoire, mais seulement 100 sont disponibles. Mémoire insuffisante !");
  expect(caption(failure, scene)).toBe("Needs 300 memory, but only 100 is available. Out of memory!");
});

test("French repair captions use localized dates and source identifiers stay intact", () => {
  const scene = fold({ scenario_id: "coverage" }, ["2026-11-02"], [], 0);
  expect(caption(event("repair"), scene, french, "fr")).toBe(`Revenir collecter le ${dayLabel("2026-11-02", "fr")}`);
  expect(caption({ ...event("buffer_allocated", { requested: 1 }), order_id: "101" }, scene, french, "fr"))
    .toBe("La commande 101 est chargée en mémoire");
});
