import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import { isJsonObject, type JsonValue } from "../src/runtime/protocol";

const base = "/workshop/lab/";

for (const [chapter, preset] of [["retry", ""], ["memory", "One day at a time"]] as const) {
  test(`local command reproduces the selected ${chapter} run`, async ({ page }) => {
    await page.goto(`${base}#${chapter}`);
    if (preset) await page.getByRole("button", { name: preset }).click();
    else {
      await page.getByRole("radio", { name: "25 units" }).check();
      await page.getByRole("button", { name: "Lock prediction" }).click();
    }
    await page.getByRole("button", { name: "Story" }).click();
    await page.getByText("Run the source locally").click();
    const command = await page.locator(".drawer code").last().innerText();
    await page.getByRole("button", { name: "Close panel" }).click();
    const words = command.split(" ");
    expect(words.slice(0, 3)).toEqual(["uv", "run", "python"]);
    const result = execFileSync("python3.12", [...words.slice(3), "--json"], {
      env: { ...process.env, PYTHONPATH: resolve("..", "src") }, encoding: "utf8",
    });
    await page.getByRole("button", { name: "Run experiment" }).click();
    await page.getByText("Advanced settings", { exact: true }).click();
    const saved = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export run" }).click();
    const path = await (await saved).path();
    if (!path) throw new Error("Expected a downloaded file");
    const recording: JsonValue = JSON.parse(readFileSync(path, "utf8"));
    if (!isJsonObject(recording)) throw new Error("Expected a run export");
    expect(recording.result).toEqual(JSON.parse(result));
  });
}

for (const manifest of ["source", "runtime"] as const) {
  test(`uncontrolled tab rejects a different ${manifest} release`, async ({ page }) => {
    await page.route(`**/${manifest}/manifest.json`, async (route) => {
      const response = await route.fetch();
      const data: JsonValue = await response.json();
      if (!isJsonObject(data)) throw new Error("Expected a manifest");
      const different = "b".repeat(64);
      const change = manifest === "runtime" ? { corePath: `core/python-${different}.zip` } : { release_id: different };
      await route.fulfill({ json: { ...data, ...change } });
    });
    await page.goto(base);
    if (manifest === "source") await page.getByRole("button", { name: "Source" }).click();
    await expect(page.getByText(/reload the page/i)).toBeVisible();
    await expect(page.getByLabel("Python source", { exact: true })).toHaveCount(0);
    if (manifest === "runtime") await expect(page.getByRole("button", { name: "Run experiment" })).toBeDisabled();
    await expect(page.getByRole("link", { name: "Read the walkthrough" })).toBeVisible();
  });
}

test("recorded presenter interactions work without JavaScript", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto(base);
    await page.getByRole("link", { name: "Read the walkthrough" }).click({ timeout: 3000 });
    await expect(page.getByRole("heading", { name: "Recorded walkthrough" })).toBeVisible();
    await page.getByText("Background worker", { exact: true }).click();
    await expect(page.getByText(/separate process shipped in the same release/)).toBeVisible();
    await expect(page.getByText(/needs 300 units with a budget of 100/)).toBeVisible();
    await page.getByText("Reveal the one-day chunks", { exact: true }).click();
    await expect(page.getByText(/10\s+modeled units.*300 logical orders/)).toBeVisible();
    const result = page.getByText(/Naive accumulation counted 50 units/);
    await expect(result).toBeHidden();
    await page.getByRole("radio", { name: "Predict 25 units" }).check();
    await expect(result).toBeVisible();
    await expect(page.getByText(/Versioned writes counted 25 units/)).toBeVisible();
    await expect(page.getByText(/next scheduled import verified 100 units and\s+3 of 3 dates/i)).toBeVisible();
  } finally {
    await context.close();
  }
});

test("uncontrolled tab rejects substituted core bytes", async ({ page }) => {
  await page.route("**/core/python-*.zip", (route) => route.fulfill({ body: "different release" }));
  await page.goto(base);
  await expect(page.getByRole("alert")).toContainText("Reload the page");
  await expect(page.getByRole("button", { name: "Run experiment" })).toBeDisabled();
});
