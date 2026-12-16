import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { login, PATIENT_BREAST } from "./helpers";

// Parcours reels contre la pile locale (Keycloak, API, HAPI FHIR, Orthanc). Aucun mock.

test("sans session : redirection vers la connexion, bandeau pilote, bascule FR/EN", async ({ page }) => {
  await page.goto("/fr/patients");
  await expect(page).toHaveURL(/\/fr\/login\?next=%2Ffr%2Fpatients/);
  await expect(page.getByTestId("pilot-strip")).toContainText("pas un dispositif médical");
  await page.getByTestId("lang-switch").click();
  await expect(page).toHaveURL(/\/en\/login/);
  await expect(page.getByTestId("pilot-strip")).toContainText("not a medical device");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});

test("les jetons ne sont jamais exposes au navigateur", async ({ page, context }) => {
  await login(page, "dr.martin");
  const cookies = await context.cookies();
  const session = cookies.find((c) => c.name === "ezaria_session");
  expect(session?.httpOnly).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  // jeton chiffre (JWE compact a 5 segments), pas un JWT Keycloak lisible
  expect(session?.value.split(".").length).toBe(5);
  const leaked = await page.evaluate(() => document.cookie + JSON.stringify(localStorage) + JSON.stringify(sessionStorage));
  expect(leaked).not.toMatch(/eyJ[A-Za-z0-9_-]{10,}\.eyJ/);
});

test("clinicien : tableau de bord, patients, dossier, biologie, essais avec revue", async ({ page }) => {
  test.setTimeout(150_000); // FHIR + recoupement des essais : plusieurs secondes quand l'API est sollicitee
  await login(page, "dr.martin");
  await expect(page.getByTestId("capabilities")).toContainText("Dossiers FHIR");
  await expect(page.getByTestId("patient-count")).toContainText("5");

  await page.getByTestId("nav-patients").click();
  await expect(page.getByTestId("patient-card")).toHaveCount(5);
  await page.getByTestId("patient-filter").fill("Kertzmann");
  await expect(page.getByTestId("patient-card")).toHaveCount(1);
  await page.getByTestId("patient-card").click();

  await expect(page).toHaveURL(new RegExp(PATIENT_BREAST));
  await expect(page.getByTestId("patient-name")).toHaveText("Ingrid Andrew Kertzmann");
  await expect(page.getByTestId("synthetic-badge")).toBeVisible();
  await expect(page.getByTestId("timeline-ribbon")).toBeVisible();
  await expect(page.locator(".list").getByText("Malignant neoplasm of breast (disorder)")).toBeVisible();
  await expect(page.locator(".prov").first()).toBeVisible();
  await expect(page.getByTestId("missing")).toContainText("reference");

  await page.getByTestId("tab-labs").click();
  await expect(page.getByTestId("lab-quality")).toContainText("220");
  await page.getByRole("link", { name: "Cholesterol [Mass/volume] in Serum or Plasma" }).click();
  await expect(page.getByTestId("lab-curve")).toBeVisible();
  expect(await page.locator(".curve circle").count()).toBeGreaterThan(5);

  await page.getByTestId("tab-trials").click();
  const trial = page.getByTestId("trial").first();
  await expect(trial).toContainText("NCT");
  await expect(trial).toContainText("Le système ne calcule pas l'éligibilité");
  const note = `revue e2e ${Date.now()}`;
  await trial.getByLabel("Informations manquantes").check({ force: true });
  await trial.locator("textarea[name=note]").fill(note);
  await trial.getByRole("button", { name: "Enregistrer la revue" }).click();
  await expect(page.getByText("Revue enregistrée")).toBeVisible();
  await expect(page.getByTestId("reviews")).toContainText(note);
});

test("RBAC : un clinicien n'ouvre pas le dossier d'un autre", async ({ page }) => {
  await login(page, "dr.nguyen");
  await page.goto(`/fr/patients/${PATIENT_BREAST}`);
  await expect(page.locator('[data-testid="state-forbidden"], [data-testid="state-not_found"]')).toBeVisible();
  await expect(page.getByTestId("patient-name")).toHaveCount(0);
});

test("chercheur : pas de dossiers patients, recherche documentaire et imagerie", async ({ page }) => {
  test.setTimeout(180_000);
  await login(page, "chercheur.demo");
  await expect(page.getByTestId("nav-patients")).toHaveCount(0);
  await page.goto("/fr/patients");
  await expect(page.getByText("réservés au rôle clinicien")).toBeVisible();

  await page.goto("/fr/literature");
  await page.getByTestId("search-input").fill("aromatase inhibitor adherence");
  await page.getByTestId("search-submit").click();
  // recherche hybride + reclassement sur CPU : 7 a 25 s mesures (lot 03), plus a froid
  await expect(page.getByTestId("citation").first()).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("citation").first()).toContainText("Citation vérifiée");

  await page.getByTestId("nav-imaging").click();
  await expect(page.getByTestId("study")).toHaveCount(12);
  await expect(page.getByTestId("imaging-metrics")).toContainText("0,865");
  const masks: number[] = [];
  page.on("response", (r) => { if (r.url().includes("/mask/")) masks.push(r.status()); });
  await page.getByTestId("study").first().click();
  await expect(page.getByTestId("viewer-stage").locator("img")).toHaveJSProperty("complete", true);
  await expect(page.getByTestId("mask-1")).toBeVisible();
  await page.getByTestId("toggle-1").uncheck();
  await expect(page.getByTestId("mask-1")).toHaveCSS("opacity", "0");
  await expect.poll(() => masks.length).toBeGreaterThan(0);
  expect(masks.every((s) => s === 200)).toBe(true);
});

test("administrateur : aucune donnee clinique ni corpus", async ({ page }) => {
  await login(page, "admin.demo");
  await expect(page.getByTestId("nav-patients")).toHaveCount(0);
  await expect(page.getByTestId("nav-literature")).toHaveCount(0);
  await expect(page.getByTestId("capabilities")).toBeVisible();
});

test("assistant : reponse locale avec citations verifiees ou abstention explicite @slow", async ({ page }) => {
  test.setTimeout(240_000);
  await login(page, "dr.martin");
  await page.goto("/fr/literature?tab=ask");
  await page.getByTestId("ask-input").fill("What is known about adherence to adjuvant aromatase inhibitors in breast cancer?");
  await page.getByTestId("ask-submit").click();
  await expect(page.getByTestId("ask-stop")).toBeVisible();
  const answer = page.getByTestId("ask-answer");
  await expect(answer).toBeVisible({ timeout: 200_000 });
  const type = await answer.getAttribute("data-answer-type");
  expect(["generated_with_citations", "evidence_only", "abstention"]).toContain(type);
  if (type === "generated_with_citations") {
    await expect(page.getByTestId("claim").first()).toBeVisible();
    await expect(page.getByTestId("evidence").first()).toContainText("Citation vérifiée");
  }
});

test("arret d'une question en cours", async ({ page }) => {
  await login(page, "dr.martin");
  await page.goto("/fr/literature?tab=ask");
  await page.getByTestId("ask-input").fill("Aromatase inhibitors and bone density");
  await page.getByTestId("ask-submit").click();
  await page.getByTestId("ask-stop").click();
  await expect(page.getByText("Requête arrêtée")).toBeVisible();
  await expect(page.getByTestId("ask-submit")).toBeVisible();
});

test("PWA : manifeste, service worker, page hors ligne, aucun cache de donnees", async ({ page, context }) => {
  const manifest = await (await page.request.get("/manifest.webmanifest")).json();
  expect(manifest.display).toBe("standalone");
  expect(manifest.icons.map((i: { purpose: string }) => i.purpose)).toContain("maskable");
  for (const icon of manifest.icons) expect((await page.request.get(icon.src)).status()).toBe(200);

  await login(page, "dr.martin");
  await page.goto(`/fr/patients/${PATIENT_BREAST}`);
  await page.waitForFunction(async () => (await navigator.serviceWorker.getRegistration())?.active?.state === "activated");
  await page.reload();
  const cached = await page.evaluate(async () => {
    const urls: string[] = [];
    for (const k of await caches.keys()) for (const r of await (await caches.open(k)).keys()) urls.push(new URL(r.url).pathname);
    return urls;
  });
  expect(cached).toContain("/fr/offline");
  expect(cached.filter((u) => u.startsWith("/api") || u.includes("/patients") || u.includes("/imaging"))).toEqual([]);

  await context.setOffline(true);
  await page.goto("/fr/patients").catch(() => {});
  await expect(page.getByText("Aucune donnée patient n'est conservée")).toBeVisible();
  await context.setOffline(false);
});

test("deconnexion : session supprimee", async ({ page }) => {
  await login(page, "dr.martin");
  await page.getByTestId("sign-out").first().click();
  await expect(page).toHaveURL(/\/fr\/login\?signedOut=1/);
  await page.goto("/fr/patients");
  await expect(page).toHaveURL(/\/fr\/login/);
});

test("accessibilite : aucune violation grave (axe) sur les pages principales", async ({ page }) => {
  // 8 pages dont une recherche hybride avec reranking (jusqu'a 30 s sur CPU) : budget elargi.
  test.setTimeout(180_000);
  await login(page, "dr.martin");
  const pages = ["/fr", "/fr/patients", `/fr/patients/${PATIENT_BREAST}`, `/fr/patients/${PATIENT_BREAST}/labs`,
    `/fr/patients/${PATIENT_BREAST}/trials`, "/fr/literature?q=aromatase", "/fr/imaging", "/en"];
  const report: Record<string, string[]> = {};
  for (const url of pages) {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    report[url] = bad.map((v) => `${v.id} (${v.nodes.length}) ${v.nodes[0]?.target.join(" ")}`);
  }
  expect(report).toEqual(Object.fromEntries(pages.map((p) => [p, []])));
});

test.describe("mobile @mobile", () => {
  test("barre d'onglets en bas, pas de debordement horizontal", async ({ page }, info) => {
    test.skip(info.project.name !== "mobile", "projet mobile uniquement");
    await login(page, "dr.martin");
    await expect(page.locator(".tabbar")).toBeVisible();
    await expect(page.locator(".sidebar")).toBeHidden();
    for (const url of ["/fr", "/fr/patients", `/fr/patients/${PATIENT_BREAST}`, `/fr/patients/${PATIENT_BREAST}/labs`, "/fr/imaging"]) {
      await page.goto(url);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, url).toBeLessThanOrEqual(1);
    }
  });
});
