import { NextResponse, type NextRequest } from "next/server";
import { DEFAULT_LOCALE, isLocale } from "@/i18n/locales";
import { SESSION_COOKIE, cookieOptions, refreshTokens, seal, sessionFromTokens, unseal, type Session } from "@/lib/session";

const PUBLIC_PAGES = new Set(["login", "offline"]);

function preferredLocale(req: NextRequest): string {
  const header = req.headers.get("accept-language") ?? "";
  for (const part of header.split(",")) {
    const tag = part.split(";")[0].trim().slice(0, 2).toLowerCase();
    if (isLocale(tag)) return tag;
  }
  return DEFAULT_LOCALE;
}

/**
 * 1. Prefixe de langue obligatoire (/fr, /en).
 * 2. Pages protegees : session requise, sinon page de connexion.
 * 3. Jeton d'acces renouvele avant expiration (le cookie ne peut etre ecrit qu'ici ou dans un handler).
 */
export async function proxy(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const seg = pathname.split("/")[1];
  if (!isLocale(seg)) {
    return NextResponse.redirect(new URL(`/${preferredLocale(req)}${pathname === "/" ? "" : pathname}${search}`, req.url));
  }
  const page = pathname.split("/")[2] ?? "";
  if (PUBLIC_PAGES.has(page)) return NextResponse.next();

  const session = await unseal<Session>(req.cookies.get(SESSION_COOKIE)?.value);
  const now = Math.floor(Date.now() / 1000);
  const toLogin = () => {
    const r = NextResponse.redirect(new URL(`/${seg}/login?next=${encodeURIComponent(pathname + search)}`, req.url));
    r.cookies.delete(SESSION_COOKIE);
    return r;
  };
  if (!session || session.rexp <= now) return toLogin();
  if (session.exp - now > 60) return NextResponse.next();

  const tokens = await refreshTokens(session.rt).catch(() => null);
  if (!tokens) return toLogin();
  let fresh: Session;
  try {
    fresh = await sessionFromTokens(tokens);
  } catch {
    return toLogin();
  }
  const sealed = await seal(fresh, Math.max(60, fresh.rexp - now));
  // Le cookie renouvele doit etre visible des cette requete par les composants serveur.
  const headers = new Headers(req.headers);
  const others = req.cookies.getAll().filter((c) => c.name !== SESSION_COOKIE).map((c) => `${c.name}=${c.value}`);
  headers.set("cookie", [...others, `${SESSION_COOKIE}=${sealed}`].join("; "));
  const res = NextResponse.next({ request: { headers } });
  res.cookies.set(SESSION_COOKIE, sealed, cookieOptions(Math.max(60, fresh.rexp - now)));
  return res;
}

export const config = {
  // Tout sauf les ressources statiques, les icones, le service worker et les routes /auth et /api.
  matcher: ["/((?!_next/|auth/|api/|icons/|brand/|sw\\.js|manifest\\.webmanifest|icon\\.svg|apple-icon\\.png|robots\\.txt).*)"],
};
