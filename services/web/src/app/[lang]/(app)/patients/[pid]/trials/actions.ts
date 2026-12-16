"use server";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { api } from "@/lib/api";

const DECISIONS = new Set(["to_discuss", "not_relevant", "needs_information"]);

/** Enregistre une revue humaine d'essai (aucune decision d'eligibilite n'est prise par le systeme). */
export async function saveReview(formData: FormData) {
  const lang = formData.get("lang") === "en" ? "en" : "fr";
  const pid = String(formData.get("pid") ?? "");
  const nct = String(formData.get("nct") ?? "");
  const decision = String(formData.get("decision") ?? "");
  const note = String(formData.get("note") ?? "").slice(0, 2000).trim();
  if (!/^[0-9a-f-]{8,64}$/i.test(pid) || !/^NCT\d{8}$/.test(nct) || !DECISIONS.has(decision)) {
    redirect(`/${lang}/patients/${pid}/trials?error=invalid`);
  }
  const res = await api(`/api/v1/patients/${encodeURIComponent(pid)}/trials/${nct}/reviews`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, note: note || null }),
  });
  revalidatePath(`/${lang}/patients/${pid}/trials`);
  redirect(`/${lang}/patients/${pid}/trials?${res.ok ? `saved=${nct}` : `error=${res.kind}`}#${nct}`);
}
