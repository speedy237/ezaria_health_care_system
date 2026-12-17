import { NextResponse, type NextRequest } from "next/server";
import { api } from "@/lib/api";

/** Confirmation humaine d'une transcription (auditee cote API, sans le texte). */
export async function POST(req: NextRequest) {
  let transcript_id = "", edited = false;
  try {
    const b = await req.json();
    transcript_id = String(b.transcript_id ?? "");
    edited = Boolean(b.edited);
  } catch { /* corps invalide */ }
  if (!/^[A-Za-z0-9_-]{8,40}$/.test(transcript_id)) return NextResponse.json({ kind: "error" }, { status: 422 });
  const res = await api("/api/v1/voice/confirm", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ transcript_id, edited }),
  });
  if (!res.ok) return NextResponse.json({ kind: res.kind }, { status: res.status || 503 });
  return NextResponse.json(res.data);
}
