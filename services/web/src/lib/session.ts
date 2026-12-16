import "server-only";
import { EncryptJWT, jwtDecrypt, createRemoteJWKSet, jwtVerify, base64url } from "jose";
import { config, oidc } from "./config";

/**
 * Session serveur : les jetons Keycloak sont chiffres (A256GCM) dans un cookie httpOnly.
 * Le navigateur ne voit jamais de jeton ; les appels a l'API passent par le serveur Next.
 */
export const SESSION_COOKIE = "ezaria_session";
export const FLOW_COOKIE = "ezaria_oidc_flow";
export type Role = "clinician" | "researcher" | "admin";

export interface Session {
  at: string;        // jeton d'acces
  rt: string;        // jeton de rafraichissement
  exp: number;       // expiration du jeton d'acces (s)
  rexp: number;      // expiration du rafraichissement (s)
  user: string;
  name: string;
  roles: Role[];
}

let key: Uint8Array | null = null;
function secretKey(): Uint8Array {
  if (!key) {
    const raw = base64url.decode(config.sessionSecret().replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_"));
    if (raw.length < 32) throw new Error("WEB_SESSION_SECRET doit faire au moins 32 octets");
    key = raw.slice(0, 32);
  }
  return key;
}

export async function seal(payload: object, ttlSeconds: number): Promise<string> {
  return new EncryptJWT({ ...payload })
    .setProtectedHeader({ alg: "dir", enc: "A256GCM" })
    .setIssuedAt()
    .setExpirationTime(`${ttlSeconds}s`)
    .encrypt(secretKey());
}

export async function unseal<T>(token: string | undefined): Promise<T | null> {
  if (!token) return null;
  try {
    const { payload } = await jwtDecrypt(token, secretKey());
    return payload as unknown as T;
  } catch {
    return null;
  }
}

let jwks: ReturnType<typeof createRemoteJWKSet> | null = null;

/** Verifie le jeton d'acces (signature, emetteur, audience) et en extrait l'identite. */
export async function identityFrom(accessToken: string): Promise<Pick<Session, "user" | "name" | "roles" | "exp">> {
  jwks ??= createRemoteJWKSet(new URL(oidc.jwks()));
  const { payload } = await jwtVerify(accessToken, jwks, { issuer: oidc.issuer(), audience: "ezaria-api" });
  const realmRoles = ((payload.realm_access as { roles?: string[] } | undefined)?.roles ?? []);
  const roles = realmRoles.filter((r): r is Role => r === "clinician" || r === "researcher" || r === "admin");
  const name = [payload.given_name, payload.family_name].filter(Boolean).join(" ") ||
    String(payload.preferred_username ?? "");
  return { user: String(payload.preferred_username ?? payload.sub), name, roles, exp: Number(payload.exp) };
}

export interface TokenSet { access_token: string; refresh_token: string; expires_in: number; refresh_expires_in: number }

export async function sessionFromTokens(t: TokenSet): Promise<Session> {
  const id = await identityFrom(t.access_token);
  const now = Math.floor(Date.now() / 1000);
  return { at: t.access_token, rt: t.refresh_token, exp: id.exp, rexp: now + t.refresh_expires_in,
           user: id.user, name: id.name, roles: id.roles };
}

export async function refreshTokens(refreshToken: string): Promise<TokenSet | null> {
  const r = await fetch(oidc.token(), {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "refresh_token", refresh_token: refreshToken, client_id: config.clientId() }),
    cache: "no-store",
  });
  return r.ok ? ((await r.json()) as TokenSet) : null;
}

export const cookieOptions = (maxAge: number) => ({
  httpOnly: true, sameSite: "lax" as const, path: "/", maxAge,
  secure: config.appUrl().startsWith("https://"),
});
