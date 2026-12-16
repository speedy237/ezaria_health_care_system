import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { Page } from "@playwright/test";

/** Mot de passe des comptes de demonstration : lu dans le .env local (jamais affiche ni committe). */
export function demoPassword(): string {
  if (process.env.EZARIA_DEMO_PASSWORD) return process.env.EZARIA_DEMO_PASSWORD;
  const env = readFileSync(resolve(__dirname, "../../../../.env"), "utf8");
  const line = env.split(/\r?\n/).find((l) => l.startsWith("EZARIA_DEMO_PASSWORD="));
  if (!line) throw new Error("EZARIA_DEMO_PASSWORD absent du .env");
  return line.slice("EZARIA_DEMO_PASSWORD=".length).trim();
}

export const PATIENT_BREAST = "49ea0c44-4dca-ee1b-92e7-69eda4ff44da"; // attribue a dr.martin
export const PATIENT_NGUYEN = "96026874"; // prefixe d'un patient de dr.nguyen

/** Connexion par le vrai formulaire Keycloak (flux code + PKCE de l'application). */
export async function login(page: Page, username: string, lang: "fr" | "en" = "fr") {
  await page.goto(`/${lang}/login`);
  await page.getByTestId("login-button").click();
  await page.waitForURL(/localhost:8180\/realms\/ezaria/);
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(demoPassword());
  await page.locator("#kc-login").click();
  await page.waitForURL(new RegExp(`localhost:3000/${lang}(/|$)`));
}
