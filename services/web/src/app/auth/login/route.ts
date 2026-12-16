import { NextResponse, type NextRequest } from "next/server";
import { base64url } from "jose";
import { config, oidc } from "@/lib/config";
import { FLOW_COOKIE, cookieOptions, seal } from "@/lib/session";
import { isLocale, DEFAULT_LOCALE } from "@/i18n/locales";

function random(bytes = 32): string {
  return base64url.encode(crypto.getRandomValues(new Uint8Array(bytes)));
}

/** Debut du flux OIDC (code + PKCE S256) vers Keycloak. */
export async function GET(req: NextRequest) {
  const lang = req.nextUrl.searchParams.get("lang") ?? DEFAULT_LOCALE;
  const locale = isLocale(lang) ? lang : DEFAULT_LOCALE;
  const nextRaw = req.nextUrl.searchParams.get("next") ?? `/${locale}`;
  const next = nextRaw.startsWith("/") && !nextRaw.startsWith("//") ? nextRaw : `/${locale}`;
  const verifier = random(48);
  const challenge = base64url.encode(new Uint8Array(
    await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const state = random(24);
  const url = new URL(oidc.authorize());
  url.search = new URLSearchParams({
    client_id: config.clientId(), response_type: "code", scope: "openid profile",
    redirect_uri: `${config.appUrl()}/auth/callback`, state,
    code_challenge: challenge, code_challenge_method: "S256",
    ui_locales: locale,
  }).toString();
  const res = NextResponse.redirect(url);
  res.cookies.set(FLOW_COOKIE, await seal({ verifier, state, next, locale }, 600), cookieOptions(600));
  return res;
}
