import { expect, test } from "@playwright/test";

const path = "/workshop/lab/";

test("lifecycle remains operable across reset during loading and execution", async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => { release = resolve; });
  let arrived: () => void = () => {};
  const requested = new Promise<void>((resolve) => { arrived = resolve; });
  let firstRequest = true;
  await page.route("**/runtime/manifest.json", async (route) => {
    if (firstRequest) {
      firstRequest = false;
      arrived();
      await gate;
      await route.abort().catch(() => {});
    } else {
      await route.continue();
    }
  });
  await page.goto(`${path}#memory`);
  await requested;
  const reset = page.getByRole("button", { name: "Reset chapter" });
  await reset.click();
  release();
  const run = page.getByRole("button", { name: "Run experiment" });
  await page.getByRole("button", { name: "Two imports at once" }).click();
  await run.click({ timeout: 20_000 });
  await reset.click();
  await expect(page.getByLabel("Logical orders")).toHaveCount(0);
  await expect(run).toBeEnabled({ timeout: 20_000 });
  await expect(page.getByLabel("Logical orders")).toHaveCount(0);
});

test("lifecycle steps one transition and pauses before the next batch", async ({ page }) => {
  await page.goto(`${path}#memory`);
  await page.getByRole("button", { name: "Two imports at once" }).click();
  await page.getByRole("button", { name: "Step", exact: true }).click({ timeout: 20_000 });
  await page.getByRole("button", { name: "Trace" }).click();
  await expect(page.getByLabel("Trace events").locator("li")).toHaveCount(1);
  await page.clock.install();
  await page.getByRole("button", { name: "Run experiment" }).click();
  const pause = page.getByRole("button", { name: "Pause", exact: true });
  await expect(pause).toBeEnabled();
  const beforePause = await pause.evaluate((button) => {
    if (!(button instanceof HTMLButtonElement) || button.disabled) throw new Error("Pause is unavailable");
    const count = document.querySelector('[aria-label="Trace events"]')?.children.length ?? 0;
    button.click();
    return count;
  });
  await expect(page.getByLabel("Run status")).toHaveText("Paused");
  const count = await page.getByLabel("Trace events").locator("li").count();
  expect(count).toBeGreaterThanOrEqual(beforePause);
  expect(count).toBeLessThanOrEqual(beforePause + 50);
  await page.clock.runFor(250);
  await expect(page.getByLabel("Trace events").locator("li")).toHaveCount(count);
});

test("lifecycle rejects imported code and keeps two tabs independent", async ({ page, context }) => {
  await context.addInitScript(() => {
    Object.defineProperty(window, "localStorage", { get: () => { throw new Error("unavailable"); } });
  });
  const other = await context.newPage();
  await page.goto(`${path}#report`);
  await other.goto(`${path}#coverage`);
  // Without storage the first-visit guide cannot be remembered, so it opens in both tabs.
  for (const tab of [page, other]) await tab.getByRole("button", { name: "Skip intro" }).click();
  await page.getByText("Advanced settings", { exact: true }).click();
  await page.getByLabel("Import run").setInputFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from('{"schema_version":1,"config":{"scenario_id":"report","code":"raise SystemExit"}}'),
  });
  await expect(page.getByRole("alert")).toContainText("code");
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.getByLabel("Report total")).toHaveText("70");
  await expect(other.getByLabel("Report total")).toHaveCount(0);
  await other.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(other.getByLabel("Report total")).toHaveText("100");
  await expect(page.getByLabel("Report total")).toHaveText("70");
});

test("lifecycle bounds imported settings and starts only one run on a double click", async ({ page }) => {
  await page.goto(`${path}#memory`);
  await page.getByText("Advanced settings", { exact: true }).click();
  const input = page.getByLabel("Import run");
  await input.setInputFiles({
    name: "out-of-bounds.json", mimeType: "application/json",
    buffer: Buffer.from('{"schema_version":1,"config":{"scenario_id":"memory","concurrency":9}}'),
  });
  await expect(page.getByRole("alert")).toContainText("concurrency must be an integer from 1 to 8");
  await input.setInputFiles({
    name: "busy-day.json", mimeType: "application/json",
    buffer: Buffer.from('{"schema_version":1,"config":{"scenario_id":"memory","fixture":"busy-day","chunk_days":1}}'),
  });
  await expect(page.getByRole("button", { name: "One busy day" })).toHaveAttribute("aria-pressed", "true");
  const run = page.getByRole("button", { name: "Run experiment" });
  await expect(run).toBeEnabled({ timeout: 20_000 });
  await run.evaluate((button) => {
    if (!(button instanceof HTMLButtonElement)) throw new Error("Missing Run button");
    button.click();
    button.click();
  });
  await expect(page.getByRole("alert")).toContainText("Modeled memory allocation needs 150 units");
  await page.getByRole("button", { name: "Trace" }).click();
  await expect(page.getByText("Schedule one import per shop for the selected dates.")).toHaveCount(1);
});

test("lifecycle shows a runtime timeout and retains accessible navigation", async ({ page }) => {
  let arrived: () => void = () => {};
  let release: () => void = () => {};
  const firstRequest = new Promise<void>((resolve) => { arrived = resolve; });
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/runtime/manifest.json", async (route) => {
    arrived();
    await gate;
    await route.abort().catch(() => {});
  });
  await page.clock.install();
  await page.goto(path);
  await firstRequest;
  await page.clock.runFor(30_100);
  await expect(page.getByRole("alert")).toContainText("The download timed out.");
  release();
  await page.getByRole("link", { name: "2 The missing day" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("The missing day");
  await expect(page.getByRole("button", { name: "Step", exact: true })).toBeDisabled();
});

for (const fixture of ["memory-concurrent", "busy-day"] as const) {
  test(`review fixes show Python's defaults for a partial ${fixture} import`, async ({ page }) => {
    await page.goto(`${path}#memory`);
    await page.getByText("Advanced settings", { exact: true }).click();
    await page.getByLabel("Import run").setInputFiles({
      name: "configuration.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ schema_version: 1, config: { scenario_id: "memory", fixture } })),
    });
    await expect(page.getByLabel("Days per chunk")).toHaveValue("1");
    await expect(page.getByLabel("Active fetches")).toHaveValue(fixture === "memory-concurrent" ? "2" : "1");
    await page.getByRole("button", { name: "Apply settings" }).click();
    await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
    if (fixture === "memory-concurrent") {
      await expect(page.getByLabel("Logical orders")).toHaveText("600");
      await expect(page.getByLabel("Peak modeled memory")).toHaveText("20");
    } else {
      await expect(page.getByRole("alert")).toContainText("Modeled memory allocation needs 150 units");
    }
  });
}
