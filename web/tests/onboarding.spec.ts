import { expect, test } from "@playwright/test";

const path = "/workshop/lab/";

test.describe("first visit", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("the guide explains the lab, can be finished, and stays dismissed", async ({ page }) => {
    await page.goto(path);
    const guide = page.getByRole("dialog", { name: "Welcome to the Missing Orders Lab" });
    await expect(guide).toBeVisible();
    await expect(page.getByRole("dialog").getByRole("button", { name: "Next" })).toBeFocused();
    await page.getByRole("dialog").getByRole("button", { name: "Next" }).click();
    await expect(page.getByRole("dialog", { name: "What you’re looking at" })).toBeVisible();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByRole("dialog", { name: "How each chapter works" })).toBeVisible();
    // Arrow keys move through the guide, not between chapters.
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("The missing report");
    await page.getByRole("dialog").getByRole("button", { name: "Next" }).click();
    await page.getByRole("button", { name: "Start the first chapter" }).click();
    await expect(page.getByRole("dialog")).toBeHidden();

    await page.reload();
    await expect(page.locator(".deck")).toBeAttached();
    await expect(page.getByRole("dialog")).toBeHidden();
    await page.getByRole("button", { name: "How this lab works" }).click();
    await expect(page.getByRole("dialog", { name: "Welcome to the Missing Orders Lab" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  });

  test("Skip intro closes the guide on the first screen", async ({ page }) => {
    await page.goto(`${path}#retry`);
    await page.getByRole("button", { name: "Skip intro" }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(page.getByText("Order #101 is worth 25.")).toBeVisible();
  });
});
