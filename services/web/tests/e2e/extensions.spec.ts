import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import { login, PATIENT_BREAST } from "./helpers";

// Lot 06 : extensions sur la pile reelle (API, Keycloak, service vocal, PostgreSQL).
const EPISODE = "885c5de4-0b53-ffb7-cec5-a613e5021027"; // dr.martin, episode dans le scenario simule
const SUD = "96026874-5d40-9ddc-35cb-531a3f2ba91e";      // dr.nguyen, autre etablissement
const WAV = resolve(__dirname, "../../../../artifacts/voice-fixtures/fr-01.wav");
const SHOTS = process.env.EZARIA_SHOTS;

test("surveillance simulee : relecture, evenements et resultat du laboratoire fictif", async ({ page }) => {
  await login(page, "dr.martin");
  await page.goto(`/fr/patients/${EPISODE}/monitoring`);
  await expect(page.getByTestId("tab-monitoring")).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("monitor-notice")).toContainText("ne sont pas des alarmes");
  await page.getByRole("button", { name: "×100" }).click();
  await page.getByTestId("monitor-start").click();
  await expect(page.getByTestId("monitor-events").locator("li")).toHaveCount(6, { timeout: 40_000 });
  await expect(page.getByTestId("monitor-clock")).toHaveText("29:50 / 30:00", { timeout: 20_000 });
  await expect(page.getByTestId("monitor-events")).toContainText("SpO₂ sous 90 %");
  await expect(page.getByTestId("monitor-start")).toHaveText(/Rejouer/);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/monitoring.png`, fullPage: true });

  await page.goto(`/fr/patients/${PATIENT_BREAST}/monitoring`);
  await expect(page.getByTestId("lab-arrivals")).toContainText("TEST-LIVE-0001");
});

test("surveillance : un autre etablissement est refuse", async ({ page }) => {
  await login(page, "dr.martin");
  const r = await page.request.get(`/api/patients/${SUD}/monitoring?interval_ms=0`);
  expect(r.status()).toBe(404);
  await page.goto(`/fr/patients/${SUD}/monitoring`);
  await expect(page.getByText("Introuvable").first()).toBeVisible();
});

test("graphe : recherche, relations et sources cliquables", async ({ page }) => {
  await login(page, "chercheur.demo");
  await page.getByTestId("nav-graph").click();
  await expect(page.getByTestId("graph-notice")).toContainText("pas un lien de causalité");
  await page.getByTestId("graph-q").fill("NCT05536128");
  await page.getByTestId("graph-q").press("Enter");
  await page.getByTestId("graph-concepts").locator("a").first().click();
  await expect(page.getByTestId("graph-edges")).toContainText("Olaparib");
  const src = page.getByTestId("graph-edges").locator("a[href^='https://clinicaltrials.gov/study/NCT05536128']").first();
  await expect(src).toBeVisible();
  await page.getByTestId("graph-edges").getByRole("link", { name: "Olaparib" }).first().click();
  await expect(page.getByTestId("graph-center")).toHaveText("Olaparib");
  // Concept MeSH : relations etayees par des notices PubMed / Europe PMC.
  await page.goto("/fr/graph?q=breast+neoplasms");
  await page.getByTestId("graph-concepts").locator("a").first().click();
  await expect(page.getByTestId("graph-edges").locator("a[href*='pubmed.ncbi.nlm.nih.gov'], a[href*='europepmc.org']").first()).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/graph.png`, fullPage: true });
});

test("dictee : brouillon a relire, rien n'est soumis avant confirmation", async ({ page }) => {
  test.skip(!existsSync(WAV), "audio de recette absent (scripts/voice-fixtures.ps1)");
  test.setTimeout(120_000);
  await login(page, "chercheur.demo");
  await page.goto("/fr/literature?tab=ask");
  let asked = false;
  page.on("request", (r) => { if (r.url().endsWith("/api/ask")) asked = true; });
  await page.getByTestId("voice-file").setInputFiles(WAV);
  await expect(page.getByTestId("voice-draft")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("voice-text")).toHaveValue(/aromatase/i);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/voice-draft.png`, fullPage: true });
  await page.getByTestId("voice-text").fill("Quelle est l'adhésion aux inhibiteurs de l'aromatase ?");
  await page.getByTestId("voice-use").click();
  await expect(page.getByTestId("ask-input")).toHaveValue("Quelle est l'adhésion aux inhibiteurs de l'aromatase ?");
  expect(asked).toBe(false);
});

test("administrateur : ni graphe ni surveillance", async ({ page }) => {
  await login(page, "admin.demo");
  await expect(page.getByTestId("nav-graph")).toHaveCount(0);
  await page.goto("/fr/graph?q=breast");
  await expect(page.getByText("Accès refusé").first()).toBeVisible();
});

test("graphe et surveillance sur mobile @mobile", async ({ page }) => {
  await login(page, "dr.martin");
  await page.goto(`/fr/patients/${EPISODE}/monitoring`);
  await expect(page.getByTestId("vital-spo2")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
  await page.goto("/fr/graph?q=olaparib");
  await expect(page.getByTestId("graph-concepts")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/graph-mobile.png`, fullPage: true });
});
