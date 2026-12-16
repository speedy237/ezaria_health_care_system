import { NextResponse, type NextRequest } from "next/server";
import { config, oidc } from "@/lib/config";
import { FLOW_COOKIE, SESSION_COOKIE, cookieOptions, seal, sessionFromTokens, unseal, type TokenSet } from "@/lib/session";

interface Flow { verifier: string; state: string; next: string; locale: string }

export async function GET(req: NextRequest) {
  const flow = await unseal<Flow>(req.cookies.get(FLOW_COOKIE)?.value);
  const code = req.nextUrl.searchParams.get("code");
  const state = req.nextUrl.searchParams.get("state");
  const fail = (reason: string) => {
    const r = NextResponse.redirect(new URL(`/${flow?.locale ?? "fr"}/login?error=${reason}`, config.appUrl()));
    r.cookies.delete(FLOW_COOKIE);
    return r;
  };
  if (!flow || !code || !state || state !== flow.state) return fail("state");
  const tr = await fetch(oidc.token(), {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code", code, client_id: config.clientId(),
      redirect_uri: `${config.appUrl()}/auth/callback`, code_verifier: flow.verifier,
    }),
    cache: "no-store",
  }).catch(() => null);
  if (!tr || !tr.ok) return fail("token");
  let session;
  try {
    session = await sessionFromTokens((await tr.json()) as TokenSet);
  } catch {
    return fail("token");
  }
  if (session.roles.length === 0) return fail("role");
  const res = NextResponse.redirect(new URL(flow.next, config.appUrl()));
  const ttl = Math.max(60, session.rexp - Math.floor(Date.now() / 1000));
  res.cookies.set(SESSION_COOKIE, await seal(session, ttl), cookieOptions(ttl));
  res.cookies.delete(FLOW_COOKIE);
  return res;
}
