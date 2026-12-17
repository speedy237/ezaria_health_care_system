import type { NextRequest } from "next/server";
import { apiStream } from "@/lib/api";

const PID = /^[A-Za-z0-9.-]{1,64}$/;

/** Relai du flux de constantes SIMULEES ; le jeton reste cote serveur. */
export async function GET(req: NextRequest, { params }: { params: Promise<{ pid: string }> }) {
  const { pid } = await params;
  if (!PID.test(pid)) return new Response(null, { status: 404 });
  const interval = Math.min(5000, Math.max(0, Number(req.nextUrl.searchParams.get("interval_ms") ?? 250) || 0));
  return apiStream(`/api/v1/patients/${pid}/monitoring/stream?interval_ms=${interval}`, req.signal);
}
