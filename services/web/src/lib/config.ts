import "server-only";

function env(name: string, fallback?: string): string {
  const v = process.env[name] ?? fallback;
  if (v === undefined || v === "") throw new Error(`Variable d'environnement manquante : ${name}`);
  return v;
}

/** Configuration serveur. Rien de tout cela n'est envoye au navigateur. */
export const config = {
  appUrl: () => env("APP_URL", "http://localhost:3000"),
  apiUrl: () => env("API_URL", "http://127.0.0.1:8000"),
  // URL vue par le navigateur (redirections) et URL joignable par le serveur (echanges de jetons)
  keycloakPublic: () => env("KEYCLOAK_PUBLIC_URL", "http://localhost:8180"),
  keycloakInternal: () => env("KEYCLOAK_INTERNAL_URL", process.env.KEYCLOAK_PUBLIC_URL ?? "http://localhost:8180"),
  realm: () => env("KEYCLOAK_REALM", "ezaria"),
  clientId: () => env("KEYCLOAK_CLIENT_ID", "ezaria-web"),
  sessionSecret: () => env("WEB_SESSION_SECRET"),
  ohifUrl: () => env("OHIF_PUBLIC_URL", "http://127.0.0.1:8042/ohif/viewer"),
};

export const oidc = {
  issuer: () => `${config.keycloakPublic()}/realms/${config.realm()}`,
  authorize: () => `${config.keycloakPublic()}/realms/${config.realm()}/protocol/openid-connect/auth`,
  logout: () => `${config.keycloakPublic()}/realms/${config.realm()}/protocol/openid-connect/logout`,
  token: () => `${config.keycloakInternal()}/realms/${config.realm()}/protocol/openid-connect/token`,
  jwks: () => `${config.keycloakInternal()}/realms/${config.realm()}/protocol/openid-connect/certs`,
};
