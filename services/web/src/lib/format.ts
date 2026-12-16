import type { Locale } from "@/i18n/locales";

const tag = (l: Locale) => (l === "fr" ? "fr-FR" : "en-GB");

export function fmtDate(value: string | null | undefined, lang: Locale, withTime = false): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return new Intl.DateTimeFormat(tag(lang), withTime
    ? { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Paris" }
    : { dateStyle: "medium", timeZone: "Europe/Paris" }).format(d);
}

export function fmtNum(value: number | null | undefined, lang: Locale, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(tag(lang), { maximumFractionDigits: digits }).format(value);
}

export function fmtFixed(value: number | null | undefined, lang: Locale, digits = 3): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(tag(lang), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
}

/** "Ingrid581 Andrew29 Kertzmann286" -> "Ingrid Andrew Kertzmann" (Synthea suffixe des chiffres) */
export function cleanName(name: string): string {
  return name.replace(/(\p{L})\d+/gu, "$1");
}

export function initials(name: string): string {
  const parts = cleanName(name).split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts.at(-1)?.[0] ?? "")).toUpperCase();
}

/** Lien externe issu des donnees (corpus, essais) : seuls http et https sont rendus (lot 08,
 *  un « javascript: » dans une source serait execute au clic malgre la CSP). */
export function safeExternalUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const u = new URL(value);
    return u.protocol === "https:" || u.protocol === "http:" ? u.toString() : null;
  } catch {
    return null;
  }
}
