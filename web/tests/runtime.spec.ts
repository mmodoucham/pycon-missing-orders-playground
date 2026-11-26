import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { isJsonObject, type JsonValue } from "../src/runtime/protocol";

const labPath = "/workshop/lab/";
const story = "Watch the report’s bars.";
const runtimeStatus = "#runtime-status";

test("runtime returns the same completed trace as CPython", async ({ context, page, baseURL }) => {
  const foreignRequests: string[] = [];
  const runtimeAssets: string[] = [];
  const origin = new URL(baseURL ?? page.url()).origin;
  context.on("request", (request) => {
    const url = new URL(request.url());
    if (url.origin !== origin) foreignRequests.push(url.href);
    if (url.pathname.startsWith(`${labPath}runtime/`)) runtimeAssets.push(url.pathname);
  });

  await page.goto(`${labPath}#retry`);
  await expect(page.locator(runtimeStatus)).toHaveText("Python ready", { timeout: 20_000 });
  await page.getByRole("radio", { name: "25 units" }).check();
  await page.getByRole("button", { name: "Lock prediction" }).click();
  await page.getByRole("button", { name: "Count each order once" }).click();
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.getByLabel("Run status")).toHaveText("Run finished");
  await expect(page.getByLabel("Report total")).toHaveText("25");

  await page.getByText("Advanced settings", { exact: true }).click();
  const downloadStarted = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export run" }).click();
  const download = await downloadStarted;
  const path = await download.path();
  expect(path).toBeTruthy();
  if (path === null) throw new Error("The browser did not save the run file.");
  const browserResult: JsonValue = JSON.parse(readFileSync(path, "utf-8"));
  if (!isJsonObject(browserResult) || !isJsonObject(browserResult.result) || !isJsonObject(browserResult.result.report)) {
    throw new Error("Invalid run export.");
  }

  const root = resolve(process.cwd(), "..");
  const command = ["-m", "smallteams", "run", "retry", "--policy", "safe", "--json"];
  const localResult = execFileSync("python3.12", command, {
    cwd: root, env: { ...process.env, PYTHONPATH: resolve(root, "src") }, encoding: "utf-8",
  });
  expect(browserResult.result).toEqual(JSON.parse(localResult));
  const outputPath = process.env.PARITY_RESULT_PATH;
  if (outputPath) writeFileSync(outputPath, JSON.stringify({
    order_count: browserResult.result.report.order_count,
    total: browserResult.result.report.total,
  }));
  expect(foreignRequests).toEqual([]);
  expect(runtimeAssets).toContain(`${labPath}runtime/manifest.json`);
  expect(runtimeAssets.some((asset) => asset.endsWith(".wasm"))).toBe(true);
});

test("runtime failure leaves the story readable and Reset starts Python", async ({ context, page }) => {
  const wasm = "**/pyodide.asm.wasm";
  await context.route(wasm, (route) => route.fulfill({ status: 404 }));
  await page.goto(labPath);
  await expect(page.getByText(story)).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Python could not start", { timeout: 20_000 });
  await expect(page.getByRole("button", { name: "Run experiment" })).toBeDisabled();
  await context.unroute(wasm);
  await page.getByRole("button", { name: "Reset chapter" }).click();
  await expect(page.locator(runtimeStatus)).toHaveText("Python ready", { timeout: 20_000 });
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.getByLabel("Report total")).toHaveText("70");
});

test("runtime Retry recovers after a malformed manifest is repaired", async ({ page }) => {
  const manifest = "**/runtime/manifest.json";
  await page.route(manifest, (route) => route.fulfill({ json: { schemaVersion: 0 } }));
  await page.goto(labPath);
  await expect(page.getByRole("alert")).toContainText("Invalid Python runtime manifest");
  await page.unroute(manifest);
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.locator(runtimeStatus)).toHaveText("Python ready", { timeout: 20_000 });
});
