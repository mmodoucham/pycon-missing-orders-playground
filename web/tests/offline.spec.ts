import { expect, test } from "@playwright/test";
import { releaseServer } from "./releaseServer";

const base = "/workshop/lab/";
const status = "#offline-status";
const wasm = "runtime/0.27.7/pyodide.asm.wasm";

test.describe("offline static release", () => {
  // The release server runs on its own origin, so mark the guide as seen there too.
  test.beforeEach(async ({ context }) => {
    await context.addInitScript(() => {
      try { window.localStorage.setItem("missing-orders-lab:onboarded:v1", "1"); } catch { /* storage blocked */ }
    });
  });

  test.use({ serviceWorkers: "allow" });
  test.skip(({ browserName }) => browserName !== "chromium", "Service worker offline scenarios run in Chromium");

  test("requires a successful first online visit", async ({ context, page }) => {
    await context.setOffline(true);
    await expect(page.goto(base)).rejects.toThrow();
    await context.setOffline(false);
    await page.goto(base);
    await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
  });

  test("revisits a nested deep link offline and resets the real runtime", async ({ context, page }) => {
    await page.goto(base);
    await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
    await context.setOffline(true);
    await page.goto(`${base}#coverage`, { waitUntil: "load" });
    await page.reload();
    await expect(page.getByRole("heading", { name: "The missing day", level: 1 })).toBeVisible();
    const headers = await page.evaluate(async (path) => {
      const response = await fetch(path, { method: "HEAD", cache: "no-store" });
      return { status: response.status, type: response.headers.get("content-type"), bytes: (await response.text()).length };
    }, wasm);
    expect(headers).toEqual({ status: 200, type: "application/wasm", bytes: 0 });
    await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
    await expect(page.getByLabel("Report total")).toHaveText("100");
    await page.getByRole("button", { name: "Reset chapter" }).click();
    await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 20_000 });
    await expect(page.getByLabel("Report total")).toHaveText("100");
    await page.getByRole("link", { name: "Read the walkthrough" }).click();
    await expect(page.getByRole("heading", { name: "Recorded walkthrough" })).toBeVisible();
  });

  test("revokes readiness after eviction and repairs online", async ({ context, page }) => {
    await page.goto(base);
    await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
    await context.setOffline(true);
    await page.evaluate(async (path) => {
      const names = await caches.keys();
      for (const name of names) {
        const cache = await caches.open(name);
        await cache.delete(new URL(path, location.href));
      }
    }, wasm);
    await page.reload();
    await expect(page.locator(status)).not.toHaveText("Offline ready");
    await expect(page.locator("#runtime-status")).toHaveText("Python unavailable", { timeout: 20_000 });
    await expect(page.getByText("Read the walkthrough", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Run experiment" })).toBeDisabled();
    await context.setOffline(false);
    await page.getByRole("button", { name: "Retry", exact: true }).click();
    await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
    await expect(page.locator("#runtime-status")).toHaveText("Python ready", { timeout: 20_000 });
  });

  test("keeps the active tab on a complete release until a waiting update activates", async ({ context, page }) => {
    const server = await releaseServer(base);
    const target = `${server.origin}${base}`;
    const runtime = "runtime/manifest.json";
    try {
      await page.goto(target);
      await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
      const observer = await context.newPage();
      await observer.goto(`${server.origin}/observer`);
      const upgraded = server.upgrade();
      await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.update());
      await expect.poll(() => page.evaluate(async () => (
        (await navigator.serviceWorker.getRegistration())?.waiting?.state
      )), { timeout: 20_000 }).toBe("installed");

      const oldManifest = await page.evaluate(async (path) => (await fetch(path, { cache: "no-cache" })).text(), runtime);
      expect(oldManifest).not.toContain("updateProbe");
      server.stall(runtime);
      const start = server.requests.length;
      await page.getByRole("button", { name: "Reset chapter" }).click();
      await page.getByRole("button", { name: "Run experiment" }).click({ timeout: 8_000 });
      await expect(page.getByLabel("Report total")).toHaveText("70");
      expect(server.requests.slice(start)).toContain(runtime);
      server.stall(undefined);
      const oldInventory = await page.evaluate(async () => (await fetch("site-manifest.json")).text());
      expect(oldInventory).toContain(server.release);

      await page.close();
      await expect.poll(() => observer.evaluate(() => caches.keys()), { timeout: 20_000 }).toEqual([
        expect.stringContaining(upgraded),
      ]);
      const next = await context.newPage();
      await next.goto(target);
      await expect(next.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
      await expect(next.locator("#runtime-status")).toHaveText("Python ready", { timeout: 20_000 });
      await next.getByRole("button", { name: "Source" }).click();
      await expect(next.getByLabel("Python source", { exact: true })).toBeVisible();
      const newManifest = await next.evaluate(async (path) => (await fetch(path, { cache: "no-cache" })).text(), runtime);
      expect(newManifest).toContain("updateProbe");
    } finally {
      await server.close();
    }
  });

  test("withholds readiness when a required asset is missing or has the wrong digest", async ({ page }) => {
    const server = await releaseServer(base);
    try {
      server.hide("THIRD_PARTY_NOTICES.md");
      await page.goto(`${server.origin}${base}`);
      await expect(page.locator("#runtime-status")).toHaveText("Python ready", { timeout: 20_000 });
      await expect(page.locator(status)).toHaveText("Offline access unavailable", { timeout: 20_000 });
      server.hide(undefined);
      server.corrupt("THIRD_PARTY_NOTICES.md");
      const retry = page.getByRole("button", { name: "Retry offline setup" });
      let start = server.requests.length;
      await retry.click();
      await expect.poll(() => server.requests.slice(start), { timeout: 20_000 }).toContain("THIRD_PARTY_NOTICES.md");
      await expect(page.locator(status)).toHaveText("Offline access unavailable", { timeout: 20_000 });
      server.corrupt(undefined);
      start = server.requests.length;
      await retry.click();
      await expect.poll(() => server.requests.slice(start), { timeout: 20_000 }).toContain("THIRD_PARTY_NOTICES.md");
      await expect(page.locator(status)).toHaveText("Offline ready", { timeout: 20_000 });
    } finally {
      await server.close();
    }
  });

});
