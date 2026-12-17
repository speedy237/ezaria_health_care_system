import "server-only";
import { cookies } from "next/headers";
import { config } from "./config";
import { SESSION_COOKIE, unseal, type Session } from "./session";

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; kind: "unauthenticated" | "forbidden" | "not_found" | "unavailable" | "error"; reason?: string };

export async function currentSession(): Promise<Session | null> {
  const jar = await cookies();
  return unseal<Session>(jar.get(SESSION_COOKIE)?.value);
}

function classify(status: number): Exclude<ApiResult<never>, { ok: true }>["kind"] {
  if (status === 401) return "unauthenticated";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 503 || status === 502 || status === 504) return "unavailable";
  return "error";
}

/** Appel a l'API EZARIA avec le jeton de la session (cote serveur uniquement). */
export async function api<T>(path: string, init?: RequestInit & { timeoutMs?: number }): Promise<ApiResult<T>> {
  const session = await currentSession();
  if (!session) return { ok: false, status: 401, kind: "unauthenticated" };
  const { timeoutMs = 30000, signal, ...rest } = init ?? {};
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(`${config.apiUrl()}${path}`, {
      ...rest,
      headers: { Accept: "application/json", Authorization: `Bearer ${session.at}`, ...(rest.headers ?? {}) },
      cache: "no-store",
      signal: signal ? AbortSignal.any([signal, ctrl.signal]) : ctrl.signal,
    });
    if (!r.ok) {
      let reason: string | undefined;
      try {
        const body = await r.json();
        reason = typeof body.detail === "string" ? body.detail : body.detail?.reason;
      } catch { /* corps non JSON */ }
      return { ok: false, status: r.status, kind: classify(r.status), reason };
    }
    return { ok: true, data: (await r.json()) as T };
  } catch (e) {
    return { ok: false, status: 0, kind: "unavailable", reason: e instanceof Error ? e.name : "network" };
  } finally {
    clearTimeout(timer);
  }
}

/** Ressource binaire de l'API (images d'imagerie), relayee sans exposer le jeton. */
export async function apiBinary(path: string): Promise<Response> {
  const session = await currentSession();
  if (!session) return new Response(null, { status: 401 });
  try {
    const r = await fetch(`${config.apiUrl()}${path}`, {
      headers: { Authorization: `Bearer ${session.at}` }, cache: "no-store", signal: AbortSignal.timeout(30000),
    });
    return new Response(r.ok ? r.body : null, {
      status: r.status,
      headers: { "Content-Type": r.headers.get("content-type") ?? "application/octet-stream", "Cache-Control": "private, max-age=300" },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}

/** Flux SSE de l'API relaye tel quel (surveillance simulee, lot 06) ; la deconnexion du
 *  navigateur annule l'appel amont. */
export async function apiStream(path: string, signal: AbortSignal): Promise<Response> {
  const session = await currentSession();
  if (!session) return new Response(null, { status: 401 });
  try {
    const r = await fetch(`${config.apiUrl()}${path}`, {
      headers: { Authorization: `Bearer ${session.at}`, Accept: "text/event-stream" }, cache: "no-store", signal,
    });
    return new Response(r.ok ? r.body : null, {
      status: r.status,
      headers: { "Content-Type": r.ok ? "text/event-stream" : "text/plain", "Cache-Control": "no-store", "X-Accel-Buffering": "no" },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}
