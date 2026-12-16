import type { Provenance as P } from "@/lib/types";
import type { Locale } from "@/i18n/locales";
import { fmtDate } from "@/lib/format";

/** Signature Ezaria : le fil de provenance accompagne chaque valeur sourcee. */
export function Provenance({ p, lang, compact = false }: { p: P | null | undefined; lang: Locale; compact?: boolean }) {
  if (!p) return null;
  const [type, id] = p.resource.split("/");
  const title = `${p.resource} · v${p.version ?? "?"} · ${p.last_updated ?? ""}${p.synthetic ? " · synthetic" : ""}`;
  return (
    <span className="prov" title={title}>
      <b>{type}</b>
      <span>{id ? id.slice(0, 8) : ""}</span>
      {!compact && p.version ? <span>v{p.version}</span> : null}
      {!compact && p.last_updated ? <span>{fmtDate(p.last_updated, lang)}</span> : null}
    </span>
  );
}
