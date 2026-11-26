import { expect, test } from "@playwright/test";

const path = "/workshop/lab/";

test("memory usage has a solid contrasting fill and clears after releasing a batch", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto(`${path}#memory`);
  await expect(page.locator(".mem-fill")).toHaveCSS("fill", "rgb(88, 196, 221)");
  await page.getByRole("button", { name: "One day at a time", exact: true }).click();
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  const memory = page.getByRole("meter", { name: "Used memory" });
  await expect(memory).toHaveAttribute("aria-valuenow", "10", { timeout: 15_000 });
  await expect(memory).toHaveAttribute("aria-valuemax", "100");
  await expect(page.locator(".mem-usage")).toHaveText("10 / 100 used");
  await expect(page.locator(".mem-fill")).toHaveAttribute("width", "16");
  await expect(page.locator(".mem-fill")).toHaveCSS("fill-opacity", "1");
  await page.getByRole("button", { name: /Skip/ }).click();
  await expect(memory).toHaveAttribute("aria-valuenow", "0");
  await expect(page.locator(".mem-fill")).toHaveAttribute("width", "0");
});

test("a rejected allocation does not appear as used memory", async ({ page }) => {
  await page.goto(`${path}#memory`);
  await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
  await expect(page.locator(".overflow-burst")).toContainText("300 requested · rejected");
  await expect(page.getByRole("meter", { name: "Used memory" })).toHaveAttribute("aria-valuenow", "0");
  await expect(page.locator(".mem-usage")).toHaveText("0 / 100 used");
  await expect(page.getByRole("img", { name: /Animated order flow/ })).toHaveAccessibleName(/Memory: 0 of 100 units used; 300 requested units rejected/);
});
