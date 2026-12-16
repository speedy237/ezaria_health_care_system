import "server-only";
import { notFound } from "next/navigation";
import { isLocale, type Locale } from "./locales";
import type { Dict } from "./fr";

const loaders: Record<Locale, () => Promise<Dict>> = {
  fr: () => import("./fr").then((m) => m.default),
  en: () => import("./en").then((m) => m.default),
};

export async function getDictionary(lang: string): Promise<Dict> {
  if (!isLocale(lang)) notFound();
  return loaders[lang]();
}
export type { Dict };
