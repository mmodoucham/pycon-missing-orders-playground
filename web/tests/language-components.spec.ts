import { expect, test } from "@playwright/test";
import { translate } from "../src/i18n/translate";

test("French trace templates preserve the modeled quantities", () => {
  expect(translate("Modeled memory allocation needs 300 units with a budget of 100.", "fr"))
    .toBe("L’allocation de mémoire simulée nécessite 300 unités pour un budget de 100.");
  expect(translate("Fetched 10 source records into the modeled buffer.", "fr"))
    .toBe("10 enregistrements source récupérés dans le tampon simulé.");
  expect(translate("Unrecognized config field: injected.", "fr"))
    .toBe("Champ de configuration inconnu : injected.");
});

test("French retry keeps the prediction and result when switching languages", async ({ page }) => {
  await page.goto("/workshop/lab/#retry");
  const language = page.getByRole("combobox", { name: "Language / Langue" });
  await language.selectOption("fr");
  await page.getByRole("radio", { name: "50 unités" }).check();
  await page.getByRole("button", { name: "Valider la prédiction", exact: true }).click();
  await language.selectOption("en");
  await expect(page.locator(".locked-prediction")).toHaveText("Your prediction: 50 units");
  await language.selectOption("fr");
  await page.getByRole("button", { name: "Lancer l’expérience", exact: true }).click();
  await expect(page.getByLabel("Total du rapport", { exact: true })).toHaveText("50");
  await page.getByRole("button", { name: "Compter chaque commande une seule fois", exact: true }).click();
  await page.getByRole("button", { name: "Lancer l’expérience", exact: true }).click();
  await expect(page.getByLabel("Total du rapport", { exact: true })).toHaveText("25");
  await language.selectOption("en");
  await expect(page.getByLabel("Report total", { exact: true })).toHaveText("25");
});

test("French report, trace and source remain readable without translating Python", async ({ page }) => {
  await page.goto("/workshop/lab/#memory");
  await page.getByRole("combobox", { name: "Language / Langue" }).selectOption("fr");
  await page.getByRole("button", { name: "Lancer l’expérience", exact: true }).click();
  await expect(page.getByLabel("Couverture des dates")).toHaveText("0 / 30 dates vérifiées");
  await expect(page.getByRole("heading", { name: "Rapport des ventes par jour" })).toBeVisible();
  await expect(page.locator("time").first()).toHaveText("01 nov.");
  await page.locator(".panel-selector button").nth(1).click();
  await expect(page.getByRole("list", { name: "Journal des événements" }))
    .toContainText("L’allocation de mémoire simulée nécessite 300 unités pour un budget de 100.");
  await page.getByRole("button", { name: /Examiner le code : échec d’allocation/ }).click();
  await expect(page.getByLabel("Code source Python", { exact: true })).toContainText("def _transition(");
  await expect(page.getByRole("button", { name: /scheduler.py/ })).toBeVisible();
});
