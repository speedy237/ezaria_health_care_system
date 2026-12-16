# ADR 0011 — Application web Ezaria (lot 07)

- Statut : accepté (2026-12-16)
- Contexte : prompts/07_UI.md, UI_UX_SPEC, demande de Louis (application responsive, PWA, charte et iconographie Ezaria).

## Décisions

1. **Next.js 16.5.2 (App Router), React 19.3.1, rendu serveur.** Chaque page appelle l'API réelle côté serveur ; aucune donnée de démonstration, aucun indicateur inventé. Les états vides, d'erreur (401/403/404/503) et de chargement sont explicites.
2. **Authentification « backend for frontend ».** Flux OIDC code + PKCE S256 vers Keycloak (client public `ezaria-web`), échange du code côté serveur, jetons chiffrés (JWE A256GCM, clé `WEB_SESSION_SECRET`) dans un cookie httpOnly SameSite=Lax. Le navigateur ne voit jamais de jeton. Renouvellement dans `proxy.ts` ; la déconnexion révoque la session Keycloak. Les rôles affichés viennent du jeton vérifié (signature, émetteur, audience).
3. **Relais serveur** pour la question au LLM (`/api/ask`, annulable) et pour les images (`/api/imaging/...`) : le jeton reste côté serveur.
4. **API imagerie (API 0.7.0)** : `GET /api/v1/imaging/studies`, `/studies/{id}`, `/studies/{id}/image.png`, `/studies/{id}/mask/{n}.png` (clinicien et chercheur, accès audité). Les masques sont décodés du DICOM SEG binaire publié au lot 05, sans recalcul. Les métriques viennent du fichier d'évaluation versionné du lot 05.
5. **FR/EN** par segment d'URL (`/fr`, `/en`), dictionnaires typés, redirection selon `Accept-Language`.
6. **Charte** : nuit `#06273A` et turquoise `#14B89A` de la marque ; surfaces neutres ; Newsreader (titres), IBM Plex Sans (interface), IBM Plex Mono (identifiants), polices auto-hébergées par next/font (aucun appel externe à l'exécution) ; icônes lucide 18 px, trait 1,5. Signature : le « fil de provenance » (ressource FHIR, version, date) sous chaque valeur sourcée. Thème sombre automatique.
7. **PWA** : manifeste, icônes générées depuis le symbole Ezaria (`scripts/make-icons.mjs`), service worker qui ne met en cache que la coquille statique et la page hors ligne. Aucune page applicative, réponse d'API ou image médicale n'est conservée sur l'appareil.
8. **En-têtes de sécurité** : CSP sans origine externe (`'unsafe-inline'` encore requis par l'hydratation Next, nonce à prévoir), `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`.
9. **Tests de bout en bout** : Playwright 1.66 piloté sur Edge installé (le Chromium téléchargé par Playwright ne peut pas s'exécuter sur ce poste), contre la pile réelle, avec axe-core pour l'accessibilité.

## Conséquences

- L'API précharge ses modèles RAG au démarrage (`EZARIA_WARMUP=1`) : la première recherche après redémarrage passe de plus de 60 s à 7 s.
- L'interface n'est pas encore conteneurisée (lancement `npm run build` puis `npm start` sur 127.0.0.1:3000) : prévu au lot 09.
- Licences : Next.js MIT, React MIT, lucide-react ISC, jose MIT, server-only MIT, sharp Apache-2.0 (outil de build), Playwright Apache-2.0, axe-core MPL-2.0 (tests), polices IBM Plex et Newsreader SIL OFL 1.1.
