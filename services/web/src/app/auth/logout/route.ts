import { NextResponse, type NextRequest } from "next/server";
import { config, oidc } from "@/lib/config";
import { SESSION_COOKIE, unseal, type Session } from "@/lib/session";

/** Deconnexion : revoque la session Keycloak (jeton de rafraichissement) puis efface le cookie. */
export async function POST(req: NextRequest) {
  const s = await unseal<Session>(req.cookies.get(SESSION_COOKIE)?.value);
  const lang = (await req.formData().catch(() => null))?.get("lang") === "en" ? "en" : "fr";
  if (s?.rt) {
    await fetch(oidc.token().replace(/\/token$/, "/logout"), {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: config.clientId(), refresh_token: s.rt }),
      cache: "no-store",
    }).catch(() => null);
  }
  const res = NextResponse.redirect(new URL(`/${lang}/login?signedOut=1`, config.appUrl()), 303);
  res.cookies.delete(SESSION_COOKIE);
  return res;
}
