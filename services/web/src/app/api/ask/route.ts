import { NextResponse, type NextRequest } from "next/server";
import { api } from "@/lib/api";
import type { AskResult } from "@/lib/types";

/** Relai serveur vers /api/v1/ask : le jeton reste cote serveur ; l'arret du client annule l'appel. */
export async function POST(req: NextRequest) {
  let question = "";
  try {
    question = String((await req.json()).question ?? "").trim();
  } catch { /* corps invalide */ }
  if (question.length < 2 || question.length > 1000) {
    return NextResponse.json({ kind: "error", reason: "question" }, { status: 422 });
  }
  const res = await api<AskResult>("/api/v1/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, k: 5 }),
    signal: req.signal,
    timeoutMs: 180000,
  });
  if (!res.ok) return NextResponse.json({ kind: res.kind, reason: res.reason ?? null }, { status: res.status || 503 });
  return NextResponse.json(res.data, { headers: { "Cache-Control": "no-store" } });
}
