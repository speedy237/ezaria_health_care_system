import "server-only";
import { cache } from "react";
import { api } from "./api";

/** Extensions actives cote API (lot 06). En cas d'echec : aucune, l'interface n'invente rien. */
export const features = cache(async (): Promise<Set<string>> => {
  const r = await api<{ features: string[] }>("/api/v1/features", { timeoutMs: 5000 });
  return new Set(r.ok ? r.data.features : []);
});
