import { expect, test } from "@playwright/test";

test("repository link is visible in both languages and keeps the lab open", async ({ page }) => {
  await page.goto("/workshop/lab/#memory");
  const link = page.getByRole("link", { name: "GitHub repository", exact: true });
  await expect(link).toBeVisible();
  await expect(link).toHaveAttribute("href", "https://github.com/mmodoucham/pycon-missing-orders-playground");
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer");
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await expect(page.getByRole("link", { name: "Dépôt GitHub", exact: true })).toBeVisible();
});
