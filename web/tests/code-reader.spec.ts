import { expect, test } from "@playwright/test";

const path = "/workshop/lab/#memory";

test("idle code is scrollable to its last line and remains readable after a run", async ({ page }) => {
  await page.goto(path);
  await page.getByRole("button", { name: "Show the Python code running", exact: true }).click();
  const code = page.locator(".ticker-code");
  await expect(code).toHaveAttribute("tabindex", "0");
  await expect(code).toHaveCSS("overflow-y", "auto");
  await expect(code.locator(".ticker-line").first()).toBeInViewport();
  await code.evaluate(element => { element.scrollTop = element.scrollHeight; element.scrollLeft = element.scrollWidth; });
  await expect(code.locator(".ticker-line").last()).toBeInViewport();
  await expect.poll(() => code.evaluate(element => element.scrollLeft)).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(code.locator(".ticker-line.active")).toContainText('"allocation_failed"');
  await expect(code.locator(".ticker-line.active")).toBeInViewport();
  await code.evaluate(element => { element.scrollTop = 0; });
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  expect(await code.evaluate(element => element.scrollTop)).toBe(0);
});

test("expanded code shows the complete file, supports keyboard scrolling and restores focus", async ({ page }) => {
  await page.goto(path);
  await page.getByRole("button", { name: "Show the Python code running", exact: true }).click();
  const expand = page.getByRole("button", { name: "Expand code", exact: true });
  await expand.click();
  const dialog = page.getByRole("dialog", { name: "Python source code", exact: true });
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("src/smallteams/scheduler.py");
  const content = dialog.locator("pre");
  await expect(content).toContainText("def _transition(");
  await expect(content).toContainText("return replace(state, jobs=jobs, failure=reason)");
  await content.focus();
  await page.keyboard.press("PageDown");
  await expect.poll(() => content.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(expand).toBeFocused();
  await expect(page).toHaveURL(/#memory$/);
});

test("code follows playback but expanded file stays fixed while the simulation continues", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto(path);
  await page.getByRole("button", { name: "Show the Python code running", exact: true }).click();
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.locator(".ticker")).toHaveClass(/ticker-running/);
  await expect(page.locator(".ticker-line.active")).toHaveCount(1, { timeout: 10_000 });
  await page.getByRole("button", { name: "Expand code", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const file = await dialog.locator(".code-dialog-path").textContent();
  await expect(page.getByLabel("Run status")).toHaveText("Run stopped", { timeout: 15_000 });
  await expect(dialog.locator(".code-dialog-path")).toHaveText(file ?? "");
  await dialog.getByRole("button", { name: "Close expanded code", exact: true }).click();
  await expect(page.locator(".ticker")).not.toHaveClass(/ticker-running/);
});

test("French expanded code fits a narrow screen and closes without changing chapter", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(path);
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await page.getByRole("button", { name: "Voir le code Python exécuté", exact: true }).click();
  await page.getByRole("button", { name: "Agrandir le code", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Code source Python", exact: true });
  await expect(dialog).toBeInViewport();
  const box = await dialog.boundingBox();
  expect(box?.width).toBeLessThanOrEqual(390);
  await page.keyboard.press("ArrowRight");
  await expect(page).toHaveURL(/#memory$/);
  await dialog.getByRole("button", { name: "Fermer le code agrandi", exact: true }).click();
  await expect(dialog).toHaveCount(0);
});
