import { expect, test } from "@playwright/test";

const path = "/workshop/lab/";
const chapters = [
  ["report", "The missing report"],
  ["boundaries", "Find the boundary"],
  ["memory", "The oversized import"],
  ["coverage", "The missing day"],
  ["retry", "The repeated order"],
  ["recovery", "Illustrative recovery"],
] as const;

for (const [route, title] of chapters) {
  test(`chapters opens ${route} directly`, async ({ page }) => {
    await page.goto(`${path}#${route}`);
    await expect(page.getByRole("heading", { name: title, level: 1 })).toBeVisible();
    await expect(page.getByText("Simulation", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Source" }).click();
    await expect(page.getByLabel("Python source", { exact: true })).toContainText("def ");
  });
}

test("chapters first visit runs an incomplete report", async ({ page }) => {
  await page.goto(path);
  await expect(page.getByText("Watch the report’s bars.")).toBeVisible();
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.getByLabel("Report total")).toHaveText("70");
  await expect(page.getByLabel("Date coverage")).toHaveText("2 / 3 dates checked");
  await expect(page.getByRole("row", { name: /Nov 02.*Unchecked/ })).toBeVisible();
});

test("chapters keeps the retry result behind the prediction and compares writes", async ({ page }, info) => {
  await page.goto(`${path}#retry`);
  const run = page.getByRole("button", { name: "Run experiment" });
  await expect(run).toBeDisabled();
  await expect(page.getByLabel("Report total")).toHaveCount(0);
  await page.getByRole("radio", { name: "25 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).click();
  await run.click({ timeout: 20_000 });
  await expect(page.getByLabel("Report total")).toHaveText("50");
  await page.getByRole("button", { name: "Count each order once" }).click();
  await run.click();
  await expect(page.getByLabel("Report total")).toHaveText("25");
  await page.getByRole("button", { name: "Trace" }).click();
  await page.getByRole("button", { name: /Inspect source for orders saved/i }).first().click();
  const excerpt = page.getByLabel("Python source", { exact: true });
  await expect(excerpt.locator("mark")).toContainText("def persist_orders(");
  const comparison = page.getByLabel("Retry results");
  await expect(comparison).toContainText("Add every delivery50 units");
  await expect(comparison).toContainText("Count each order once25 units");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({ path: info.outputPath("retry-comparison-and-source.png"), fullPage: true });
});

test("chapters shows modeled memory failure before a bounded run", async ({ page }) => {
  await page.goto(`${path}#memory`);
  await expect(page.getByText("Modeled memory", { exact: true })).toBeVisible();
  const run = page.getByRole("button", { name: "Run experiment" });
  await run.click({ timeout: 20_000 });
  await expect(page.getByText("Modeled memory allocation needs 300 units with a budget of 100.").first()).toBeVisible();
  await page.getByRole("button", { name: "One day at a time" }).click();
  await run.click();
  await expect(page.getByLabel("Logical orders")).toHaveText("300");
  await expect(page.getByLabel("Peak modeled memory")).toHaveText("10");
  await page.getByRole("button", { name: "Two imports at once" }).click();
  await run.click();
  await expect(page.getByLabel("Logical orders")).toHaveText("600");
  await expect(page.getByLabel("Peak modeled memory")).toHaveText("20");
});

test("chapters distinguishes a checked empty day and verifies recovery", async ({ page }) => {
  await page.goto(`${path}#coverage`);
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.getByLabel("Report total")).toHaveText("100");
  await expect(page.getByLabel("Date coverage")).toHaveText("3 / 3 dates checked");
  await expect(page.getByRole("row", { name: /Nov 04.*0.*Checked, empty/ })).toBeVisible();
  await expect(page.getByText(/Before repair, 2 of 3 dates were checked.*70 units/)).toBeVisible();

  await page.getByRole("link", { name: "5 Illustrative recovery" }).click();
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.getByText("Report verified after the next scheduled import.")).toBeVisible();
  await expect(page.getByLabel("Report total")).toHaveText("100");
});

test("chapters compares modeled ownership and preserves the order across boundaries", async ({ page }) => {
  await page.goto(`${path}#boundaries`);
  const run = page.getByRole("button", { name: "Run experiment" });
  for (const [preset, detail] of [
    ["Inside the app", /one process and release/],
    ["Separate module", /Execution stays inline/],
    ["Background worker", /separate process shipped in the same release/],
    ["Separate service", /owns imports and exposes a report read contract/],
  ] as const) {
    await page.getByRole("button", { name: preset, exact: true }).click();
    await run.click({ timeout: 20_000 });
    await expect(page.getByLabel("Run status")).toHaveText("Run finished");
    await expect(page.getByLabel("Report total")).toHaveText("25");
    await expect(page.getByText(detail)).toBeVisible();
  }
});

test("chapters runs at 360px with keyboard and reduced motion", async ({ browserName, page }, info) => {
  await page.setViewportSize({ width: 360, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(path);
  // Wait for React to replace the static loading markup before tabbing into it.
  await expect(page.locator(".deck")).toBeAttached();
  await page.keyboard.press(browserName === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab");
  await expect(page.getByRole("link", { name: "Skip to experiment" })).toBeFocused();
  const focusStyle = await page.getByRole("link", { name: "Skip to experiment" }).evaluate((link) => getComputedStyle(link).outlineStyle);
  expect(focusStyle).toBe("solid");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await expect(page.locator("#runtime-status")).toHaveText("Python ready", { timeout: 20_000 });
  const run = page.getByRole("button", { name: "Run experiment" });
  await run.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Report total")).toHaveText("70");
  const outerWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(outerWidth).toBe(360);
  await page.screenshot({ path: info.outputPath("mobile-report-360.png"), fullPage: true });

  await page.setViewportSize({ width: 1280, height: 720 });
  await expect(run).toBeInViewport();
  await expect(page.getByLabel("Animated simulation").locator(".stage svg")).toBeInViewport();
  await page.screenshot({ path: info.outputPath("projector-report-1280.png") });
});

for (const sourceResponse of ["delayed", "failed"] as const) {
  test(`review fixes preserve the selected event when source metadata is ${sourceResponse}`, async ({ page }) => {
    const map = "**/source/source-map.json";
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    let firstRequest = true;
    await page.route(map, async (route) => {
      if (firstRequest) {
        firstRequest = false;
        if (sourceResponse === "failed") {
          await route.fulfill({ status: 503 });
          return;
        }
        await gate;
      }
      await route.continue();
    });
    await page.goto(`${path}#report`);
    await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
    await page.getByRole("button", { name: "Trace" }).click();
    await page.getByRole("button", { name: "Inspect source for orders saved" }).first().click();
    if (sourceResponse === "delayed") {
      await expect(page.getByText("Loading Python source…")).toBeVisible();
      release();
    } else {
      await page.getByRole("button", { name: "Reload source" }).click();
    }
    const excerpt = page.getByLabel("Python source", { exact: true });
    await expect(excerpt.locator("mark")).toContainText("def persist_orders(");
  });
}

test("review fixes focus the Run button after a keyboard prediction", async ({ page }) => {
  await page.goto(`${path}#retry`);
  await expect(page.locator("#runtime-status")).toHaveText("Python ready", { timeout: 20_000 });
  await page.getByRole("radio", { name: "25 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Run experiment" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Report total")).toHaveText("50");
});

test("review fixes focus local Python status when locking a prediction during startup", async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/runtime/manifest.json", async (route) => {
    await gate;
    await route.continue();
  });
  await page.goto(`${path}#retry`);
  await page.getByRole("radio", { name: "25 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Run status")).toBeFocused();
  release();
  await expect(page.getByRole("button", { name: "Run experiment" })).toBeFocused({ timeout: 20_000 });
});
