import { test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { login, PATIENT_BREAST } from "./helpers";

// Captures locales de preuve (lot 07). Les vues d'imagerie (images NLM Montgomery, redistribution
// non autorisee) vont dans artifacts/, hors Git ; les autres (donnees synthetiques) dans docs/.
const DOCS = resolve(__dirname, "../../../../docs/evaluation/lot07/screenshots");
const PRIVATE = resolve(__dirname, "../../../../artifacts/eval/lot07");
mkdirSync(DOCS, { recursive: true });
mkdirSync(PRIVATE, { recursive: true });

test.describe("captures @screens @mobile", () => {
  test.skip(!process.env.SCREENS, "captures sur demande : SCREENS=1");

  test("parcours clinicien", async ({ page }, info) => {
    test.setTimeout(240_000);
    const tag = info.project.name;
    const shot = (name: string, dir = DOCS) => page.screenshot({ path: `${dir}/${tag}-${name}.png`, fullPage: tag === "desktop" });
    await page.goto("/fr/login");
    await shot("01-connexion");
    await login(page, "dr.martin");
    await page.getByTestId("capabilities").waitFor();
    await shot("02-vue-ensemble");
    await page.goto("/fr/patients");
    await page.getByTestId("patient-card").first().waitFor();
    await shot("03-patients");
    await page.goto(`/fr/patients/${PATIENT_BREAST}`);
    await page.getByTestId("timeline-ribbon").waitFor();
    await shot("04-dossier");
    await page.goto(`/fr/patients/${PATIENT_BREAST}/labs?code=${encodeURIComponent("http://loinc.org|2093-3")}`);
    await page.getByTestId("lab-table").waitFor();
    await shot("05-biologie");
    await page.goto(`/fr/patients/${PATIENT_BREAST}/trials`);
    await page.getByTestId("trial").first().waitFor();
    await shot("06-essais");
    await page.goto(`/fr/literature?q=${encodeURIComponent("breast cancer aromatase inhibitor adherence")}&mode=hybrid&rerank=1`);
    await page.getByTestId("citation").first().waitFor({ timeout: 90_000 });
    await shot("07-litterature");
    await page.goto("/fr/imaging");
    await page.getByTestId("study").first().waitFor();
    await page.waitForLoadState("networkidle");
    await shot("08-imagerie", PRIVATE);
    await page.getByTestId("study").nth(3).click();
    await page.getByTestId("viewer-stage").waitFor();
    await page.waitForLoadState("networkidle");
    await shot("09-visionneuse", PRIVATE);
    await page.goto("/en/patients");
    await page.getByTestId("patient-card").first().waitFor();
    await shot("10-patients-en");
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto(`/fr/patients/${PATIENT_BREAST}`);
    await page.getByTestId("timeline-ribbon").waitFor();
    await shot("11-dossier-sombre");
  });
});
