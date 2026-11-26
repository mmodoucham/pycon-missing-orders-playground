import { expect, test } from "@playwright/test";

test("language can be chosen on the welcome screen and persists", async ({ page }) => {
  await page.addInitScript(() => localStorage.removeItem("missing-orders-lab:onboarded:v1"));
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("dialog").getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await expect(page.getByRole("dialog")).toContainText("Bienvenue");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
});

test("French memory run and language switching preserve results", async ({ page }) => {
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await page.getByRole("button", { name: "Lancer l’expérience", exact: true }).click();
  await expect(page.locator(".source-selection")).toHaveText("30 jours sélectionnés");
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("en");
  await expect(page.locator(".source-selection")).toHaveText("30 days selected");
  await expect(page.locator(".mem-usage")).toHaveText("0 / 100 used");
});

test("language selection works when browser storage is blocked", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Storage.prototype, "getItem", { value: () => { throw new Error("blocked"); } });
    Object.defineProperty(Storage.prototype, "setItem", { value: () => { throw new Error("blocked"); } });
  });
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("dialog").getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await page.getByRole("button", { name: "Passer l’introduction" }).click();
  await expect(page.getByRole("button", { name: "Lancer l’expérience", exact: true })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
});

test("French controls remain reachable on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/workshop/lab/#memory");
  const language = page.getByRole("combobox", { name: "Language / Langue" });
  await language.selectOption("fr");
  await expect(language).toBeInViewport();
  const run = page.getByRole("button", { name: "Lancer l’expérience", exact: true });
  await expect(run).toBeVisible();
  await run.click();
  await expect(page.locator(".source-selection")).toHaveText("30 jours sélectionnés");
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("switching language mid-animation preserves the current request", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.locator(".source-selection")).toHaveText("30 days selected", { timeout: 15_000 });
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await expect(page.locator(".source-selection")).toHaveText("30 jours sélectionnés");
  await page.getByRole("button", { name: /Passer/ }).click();
  await expect(page.locator(".overflow-burst")).toContainText("300 demandées");
});

test("French runtime failure keeps a translated recovery message", async ({ page }) => {
  await page.route("**/runtime/manifest.json", route => route.fulfill({ json: { schemaVersion: 0 } }));
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await expect(page.getByRole("alert")).toContainText("Python n’a pas pu démarrer.");
  await expect(page.getByRole("alert")).toContainText("Rechargez la page et réessayez.");
  await expect(page.getByRole("button", { name: "Réessayer", exact: true })).toBeVisible();
});

test("French fallback works without JavaScript and gates the retry answer", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, storageState: { cookies: [], origins: [] } });
  try {
    const page = await context.newPage();
    await page.goto(`${baseURL}/workshop/lab/`);
    await page.getByRole("link", { name: "Lire le guide en français" }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");
    await expect(page.getByRole("heading", { name: "Parcours enregistré" })).toBeVisible();
    await expect(page.locator("#retry-result")).toBeHidden();
    await page.getByRole("radio", { name: "Prédire 25 unités" }).check();
    await expect(page.locator("#retry-result")).toContainText("50");
    await expect(page.locator("#retry-result")).toContainText("25");
    await expect(page.locator("#retry-result")).toBeVisible();
  } finally { await context.close(); }
});
