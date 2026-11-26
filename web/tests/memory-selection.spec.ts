import { expect, test } from "@playwright/test";
import { fold, sceneDates } from "../src/stage/scene";
import type { TraceEvent } from "../src/runtime/model";

const dates = Array.from({ length: 30 }, (_, index) => `2026-11-${String(index + 1).padStart(2, "0")}`);
const event = (kind: string, date: string, details: TraceEvent["details"] = {}): TraceEvent => ({
  sequence: 1, tick: 1, kind, component: "worker", shop_id: "shop-a", order_id: null,
  date, job_id: "job-1", explanation: "", details,
});

test("memory selection covers the requested chunk without claiming it was fetched", () => {
  const config = { scenario_id: "memory", chunk_days: 30 } as const;
  const scene = fold(config, dates, [event("permit_acquired", dates[0]), event("allocation_failed", dates[0], { requested: 300, budget: 100 })], 2);
  expect(scene).toMatchObject({ selected: new Set(dates) });
  expect(scene.fetched.size).toBe(0);
  expect(scene.rows).toBe(0);
  expect(scene.buffer).toBe(0);
});

test("memory selection advances by chunk and clamps the final partial chunk", () => {
  const config = { scenario_id: "memory", chunk_days: 7 } as const;
  const trace = [event("permit_acquired", dates[0]), event("permit_released", dates[0]), event("permit_acquired", dates[28])];
  expect(fold(config, dates, trace, 1)).toMatchObject({ selected: new Set(dates.slice(0, 7)) });
  expect(fold(config, dates, trace, 2)).toMatchObject({ selected: new Set() });
  expect(fold(config, dates, trace, 3)).toMatchObject({ selected: new Set(dates.slice(28)) });
  expect(fold(config, dates, trace, 0)).toMatchObject({ selected: new Set() });
});

test("memory selection uses fixture defaults when imported config omits chunk size", () => {
  for (const fixture of ["memory-concurrent", "busy-day"] as const) {
    const scene = fold({ scenario_id: "memory", fixture }, dates, [event("permit_acquired", dates[0])], 1);
    expect([...scene.selected]).toEqual(dates.slice(0, 1));
  }
  expect([...fold({ scenario_id: "memory" }, dates, [event("permit_acquired", dates[0])], 1).selected]).toEqual(dates);
});

test("memory date grid matches the standard and busy-day fixtures before a run", () => {
  expect(sceneDates({ scenario_id: "memory" }, undefined, [])).toEqual(dates);
  expect(sceneDates({ scenario_id: "memory", fixture: "busy-day" }, undefined, [])).toEqual(dates.slice(0, 1));
});

test("oversized animation selects all dates before allocation fails and resets cleanly", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/workshop/lab/#memory");
  await expect(page.locator(".stage .day")).toHaveCount(30);
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.locator(".stage .day.selected")).toHaveCount(30, { timeout: 15_000 });
  await expect(page.locator(".overflow-burst")).toHaveCount(0);
  await expect(page.locator(".source-selection")).toHaveText("30 days selected");
  await expect(page.locator(".stage svg")).toHaveAccessibleName(/Source: 30 days selected/);
  await page.getByRole("button", { name: /Skip/ }).click();
  await expect(page.getByLabel("Date coverage")).toHaveText("0 / 30 dates checked");
  await expect(page.locator(".stage .day.selected")).toHaveCount(30);
  await page.getByRole("button", { name: "Replay" }).click();
  await expect(page.locator(".stage .day.selected")).toHaveCount(0);
  await page.getByRole("button", { name: "Reset chapter" }).click();
  await expect(page.locator(".stage .day.selected")).toHaveCount(0);
  await page.getByRole("button", { name: "One day at a time", exact: true }).click();
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.locator(".stage .day.selected")).toHaveCount(1, { timeout: 15_000 });
  await expect(page.locator(".source-selection")).toHaveText("1 day selected");
  await page.getByRole("button", { name: /Skip/ }).click();
  await expect(page.locator(".stage .day.selected")).toHaveCount(0);
  await expect(page.locator(".stage .day.fetched")).toHaveCount(30);
});

test("reduced-motion oversized import retains all requested dates", async ({ page }) => {
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.locator(".stage .day.selected")).toHaveCount(30);
  await expect(page.locator(".stage .day.fetched")).toHaveCount(0);
});
