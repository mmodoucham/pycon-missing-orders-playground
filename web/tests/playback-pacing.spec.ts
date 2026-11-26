import { expect, test } from "@playwright/test";

test.use({ reducedMotion: "no-preference" });

const path = "/workshop/lab/";

test("playback leaves the first caption readable and Skip still finishes the run", async ({ page }) => {
  await page.goto(`${path}#memory`);
  await page.getByRole("button", { name: "One day at a time", exact: true }).click();
  // Measure the DOM's actual dwell rather than sleeping after a delayed driver assertion.
  await page.evaluate(() => {
    const caption = document.querySelector<HTMLElement>(".stage-caption");
    if (!caption) throw new Error("Missing caption");
    let started: number | undefined;
    const observer = new MutationObserver(() => {
      if (caption.textContent === "Night time: the import is scheduled") {
        started ??= performance.now();
      } else if (started !== undefined) {
        caption.dataset.firstDwell = String(performance.now() - started);
        observer.disconnect();
      }
    });
    observer.observe(caption, { childList: true, subtree: true, characterData: true });
  });
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  const caption = page.locator(".stage-caption span");
  await expect.poll(async () => Number(await page.locator(".stage-caption").getAttribute("data-first-dwell")))
    .toBeGreaterThanOrEqual(1_400);
  await page.getByRole("button", { name: "Skip" }).click();
  await expect(page.getByLabel("Logical orders")).toHaveText("300");
  await expect(page.getByLabel("Peak modeled memory")).toHaveText("10");
  await page.getByRole("button", { name: "Replay" }).click();
  await expect(page.getByLabel("Logical orders")).toHaveCount(0);
  await page.getByRole("button", { name: "Reset chapter" }).click();
  await expect(page.getByLabel("Logical orders")).toHaveCount(0);
  await expect(caption).toBeEmpty();
});

test("playback keeps reduced-motion runs immediate", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`${path}#memory`);
  await page.getByRole("button", { name: "One day at a time", exact: true }).click();
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.getByLabel("Logical orders")).toHaveText("300", { timeout: 3_000 });
});

test("playback gives the crash and changed repeat result time to read", async ({ page }) => {
  test.setTimeout(45_000);
  await page.goto(`${path}#retry`);
  await page.getByRole("button", { name: "Show the Python code running" }).click();
  await page.getByRole("radio", { name: "25 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).click();
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  const caption = page.locator(".stage-caption span");
  await expect(caption).toHaveText('Crash! The order was saved, but the worker never said “done”', { timeout: 15_000 });
  await expect(page.locator(".ticker-event")).toContainText("worker_restarted");
  await page.waitForTimeout(1_500);
  await expect(caption).toHaveText('Crash! The order was saved, but the worker never said “done”');
  await expect(page.locator(".ticker-event")).toContainText("worker_restarted");
  await expect(caption).toHaveText("Saved again: +25, counted twice", { timeout: 12_000 });
  await page.waitForTimeout(1_050);
  await expect(caption).toHaveText("Saved again: +25, counted twice");
  await page.getByRole("button", { name: "Skip" }).click();
  await expect(page.getByLabel("Report total")).toHaveText("50");
});
