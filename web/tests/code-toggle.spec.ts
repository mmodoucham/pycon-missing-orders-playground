import { expect, test } from "@playwright/test";

for (const locale of ["en", "fr"] as const) {
  test(`code toggle shows a source failure and recovers in ${locale}`, async ({ page }) => {
    const map = "**/source/source-map.json";
    await page.route(map, route => route.fulfill({ status: 503 }));
    await page.goto("/workshop/lab/#memory");
    if (locale === "fr") await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
    await page.getByRole("button", { name: locale === "en" ? "Show the Python code running" : "Voir le code Python exécuté", exact: true }).click();
    const ticker = page.locator(".ticker");
    await expect(ticker.getByRole("alert")).toBeVisible();
    await expect(ticker).not.toContainText(locale === "en" ? "Loading code…" : "Chargement du code…");
    await page.unroute(map);
    await ticker.getByRole("button", { name: locale === "en" ? "Reload source" : "Recharger le code source", exact: true }).click();
    await expect(ticker.locator(".ticker-code")).toContainText("def _transition(");
    await expect(ticker.getByRole("alert")).toHaveCount(0);
    await page.getByRole("button", { name: locale === "en" ? "Run experiment" : "Lancer l’expérience", exact: true }).click();
    await expect(ticker.locator(".ticker-line.active")).toContainText('"allocation_failed"');
    await expect(ticker.locator(".ticker-line.active")).toBeInViewport();
  });
}

test("code toggle shows source before a run and follows the retry event", async ({ page }) => {
  await page.goto("/workshop/lab/#retry");
  await page.getByRole("button", { name: "Show the Python code running", exact: true }).click();
  await expect(page.locator(".ticker-file")).toHaveText("importer.py");
  await expect(page.locator(".ticker-code")).toContainText("def chunk_dates(");
  await page.getByRole("radio", { name: "50 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).click();
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.getByLabel("Report total", { exact: true })).toHaveText("50");
  await expect(page.locator(".ticker-line.active")).toHaveCount(1);
  await expect(page.locator(".ticker-line.active")).toBeInViewport();
  await page.getByRole("button", { name: "Hide the Python code", exact: true }).click();
  await expect(page.locator(".ticker")).toHaveCount(0);
});


test("memory code stays above the heap and report at presentation size", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("button", { name: "Show the Python code running", exact: true }).click();
  await page.getByRole("button", { name: "Run experiment", exact: true }).click();
  await expect(page.locator(".overflow-burst")).toBeVisible();
  await expect.poll(async () => {
    const code = await page.locator(".ticker-code").boundingBox();
    const heap = await page.locator(".heap").boundingBox();
    if (!code || !heap) return -1;
    return heap.y - (code.y + code.height);
  }).toBeGreaterThanOrEqual(0);
  const report = await page.locator(".theater-side .report").boundingBox();
  expect(report?.height).toBeGreaterThan(0);
});
