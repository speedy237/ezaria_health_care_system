/* Ezaria service worker.
 * Met en cache UNIQUEMENT la coquille statique (icones, logos, pages hors ligne).
 * Aucune page applicative, aucune reponse /api, aucune image medicale n'est conservee :
 * hors connexion, l'utilisateur voit la page hors ligne, jamais une donnee patient perimee. */
const CACHE = "ezaria-shell-v1";
const SHELL = [
  "/fr/offline", "/en/offline",
  "/icons/icon-192.png", "/icons/icon-512.png", "/icon.svg",
  "/brand/ezaria-logo-on-light.svg", "/brand/ezaria-logo-on-dark.svg",
  "/brand/ezaria-mark-on-light.svg", "/brand/ezaria-mark-on-dark.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  // Navigations : toujours le reseau ; page hors ligne si le serveur est injoignable.
  if (req.mode === "navigate") {
    const lang = url.pathname.startsWith("/en") ? "en" : "fr";
    event.respondWith(fetch(req).catch(() => caches.match(`/${lang}/offline`)));
    return;
  }
  // Ressources statiques de la coquille : cache d'abord.
  if (SHELL.includes(url.pathname) || url.pathname.startsWith("/_next/static/")) {
    event.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok && url.pathname.startsWith("/_next/static/")) {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy));
      }
      return res;
    })));
  }
  // Tout le reste (/api, pages, images medicales) : reseau seulement, jamais mis en cache.
});
