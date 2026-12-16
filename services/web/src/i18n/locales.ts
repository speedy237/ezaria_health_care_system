export const LOCALES = ["fr", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "fr";
export const isLocale = (v: string | undefined | null): v is Locale => v === "fr" || v === "en";
