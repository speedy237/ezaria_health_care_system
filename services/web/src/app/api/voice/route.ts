import { NextResponse, type NextRequest } from "next/server";
import { api } from "@/lib/api";

const MAX = 10 * 1024 * 1024;

/** Relai de l'audio vers /api/v1/voice/transcribe (Whisper local). Rien n'est conserve. */
export async function POST(req: NextRequest) {
  const type = (req.headers.get("content-type") ?? "").split(";")[0].trim();
  if (!type.startsWith("audio/")) return NextResponse.json({ kind: "error", reason: "audio" }, { status: 415 });
  const lang = req.nextUrl.searchParams.get("language");
  const language = lang === "fr" || lang === "en" ? lang : "auto";
  const body = await req.arrayBuffer();
  if (body.byteLength === 0 || body.byteLength > MAX) return NextResponse.json({ kind: "error", reason: "size" }, { status: 413 });
  const res = await api(`/api/v1/voice/transcribe?language=${language}`, {
    method: "POST", headers: { "Content-Type": type }, body, signal: req.signal, timeoutMs: 120000,
  });
  if (!res.ok) return NextResponse.json({ kind: res.kind, reason: res.reason ?? null }, { status: res.status || 503 });
  return NextResponse.json(res.data, { headers: { "Cache-Control": "no-store" } });
}
