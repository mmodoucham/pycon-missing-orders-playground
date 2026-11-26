import { expect, test } from "@playwright/test";

test("Start fresh clears the lab session and preferences but preserves unrelated storage", async ({ page }) => {
  await page.goto("/workshop/lab/#retry");
  await page.evaluate(() => localStorage.setItem("unrelated-preference", "keep"));
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await page.getByRole("radio", { name: "50 unités" }).check();
  await page.getByRole("button", { name: "Valider la prédiction" }).click();
  await page.getByRole("button", { name: "Lancer l’expérience", exact: true }).click();
  await expect(page.getByLabel("Total du rapport", { exact: true })).toHaveText("50");
  await page.getByRole("button", { name: "Tout recommencer", exact: true }).click();
  await expect(page).toHaveURL(/\/workshop\/lab\/$/);
  await expect(page.getByRole("dialog")).toContainText("Welcome to the Missing Orders Lab");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { name: "The missing report", exact: true })).toBeAttached();
  await expect(page.locator(".locked-prediction")).toHaveCount(0);
  await expect(page.getByLabel("Report total", { exact: true })).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("missing-orders-lab:onboarded:v1"))).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("unrelated-preference"))).toBe("keep");
  await page.getByRole("button", { name: "Skip intro" }).click();
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.getByLabel("Report total", { exact: true })).toHaveText("70");
});

test("Start fresh interrupts active playback and works without storage", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Storage.prototype, "getItem", { value: () => { throw new Error("blocked"); } });
    Object.defineProperty(Storage.prototype, "setItem", { value: () => { throw new Error("blocked"); } });
    Object.defineProperty(Storage.prototype, "removeItem", { value: () => { throw new Error("blocked"); } });
  });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("button", { name: "Skip intro" }).click();
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.getByLabel("Run status")).toHaveText("Playing animation");
  await page.getByRole("button", { name: "Start fresh", exact: true }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.locator(".source-selection")).toHaveCount(0);
  await expect(page).toHaveURL(/\/workshop\/lab\/$/);
});
