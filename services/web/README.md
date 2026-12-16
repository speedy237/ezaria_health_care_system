# Ezaria — application web (lot 07)

Interface du pilote de recherche EZARIA : Next.js 16, FR/EN, responsive, installable (PWA).
Pilote de recherche sur données synthétiques et publiques ; pas un dispositif médical.

## Lancer en local

Prérequis : pile Docker démarrée (`docker compose --profile core --profile imaging up -d`), Node 24.

```powershell
cd services/web
Copy-Item .env.example .env.local   # puis renseigner WEB_SESSION_SECRET
npm ci
npm run build
npm start -- -p 3000 -H 127.0.0.1
```

Ouvrir http://localhost:3000 (l'URL de redirection Keycloak est `http://localhost:3000/auth/callback`).

## Tests

```powershell
npx playwright test                    # parcours réels, Edge installé (PW_CHANNEL=chrome possible)
$env:SCREENS="1"; npx playwright test  # captures dans docs/evaluation/lot07/screenshots
```

Les tests lisent `EZARIA_DEMO_PASSWORD` dans le `.env` racine, sans l'afficher.

## Repères

- `src/proxy.ts` : langue, session obligatoire, renouvellement des jetons.
- `src/app/auth/*` : OIDC code + PKCE, session chiffrée httpOnly, déconnexion.
- `src/lib/api.ts` : appels serveur à l'API EZARIA avec le jeton de session.
- `src/app/globals.css` : charte Ezaria (couleurs, typographie, composants).
- `public/sw.js` : service worker limité à la coquille et à la page hors ligne.
- Décisions : `docs/adr/0011-application-web.md`.
