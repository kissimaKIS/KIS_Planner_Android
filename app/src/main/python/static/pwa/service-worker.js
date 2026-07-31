/**
 * TechPlanner — Service Worker (PWA)
 * Gère le cache pour un accès hors-ligne partiel et
 * une expérience "app native" sur Android/iOS.
 */

const CACHE_NAME    = 'techplanner-v1';
const CACHE_OFFLINE = 'techplanner-offline-v1';

// Ressources à mettre en cache immédiatement (shell de l'app)
const RESSOURCES_STATIQUES = [
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
];

// Page affichée quand totalement hors-ligne
const PAGE_OFFLINE = '/offline/';

// ─────────────────────────────────────────────
// INSTALLATION
// ─────────────────────────────────────────────
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_OFFLINE).then(cache => {
      return cache.addAll(RESSOURCES_STATIQUES).catch(() => {
        // Ignorer les erreurs si les icônes n'existent pas encore
      });
    })
  );
  self.skipWaiting();
});

// ─────────────────────────────────────────────
// ACTIVATION — Nettoyage des anciens caches
// ─────────────────────────────────────────────
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(
        keys
          .filter(k => k !== CACHE_NAME && k !== CACHE_OFFLINE)
          .map(k => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

// ─────────────────────────────────────────────
// STRATÉGIE DE CACHE : Network First
// (priorité réseau pour les données fraîches,
//  fallback cache pour les assets statiques)
// ─────────────────────────────────────────────
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);

  // Ignorer les requêtes non-GET et les APIs
  if (event.request.method !== 'GET') return;
  if (url.pathname.startsWith('/admin/')) return;

  // Assets statiques → Cache First
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then(cached => {
        if (cached) return cached;
        return fetch(event.request).then(response => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then(c => c.put(event.request, clone));
          }
          return response;
        });
      })
    );
    return;
  }

  // Pages de l'app → Network First avec fallback
  event.respondWith(
    fetch(event.request)
      .then(response => {
        // Mettre en cache les pages réussies
        if (response.ok && !url.pathname.includes('/htmx/')) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then(c => c.put(event.request, clone));
        }
        return response;
      })
      .catch(() => {
        // Pas de réseau → chercher en cache
        return caches.match(event.request).then(cached => {
          if (cached) return cached;
          // Retourner une réponse offline générique
          return new Response(
            `<!DOCTYPE html>
            <html lang="fr">
            <head><meta charset="UTF-8"><title>Hors ligne</title>
            <style>
              body{font-family:sans-serif;background:#0f172a;color:#94a3b8;
                   display:flex;align-items:center;justify-content:center;
                   min-height:100vh;text-align:center;padding:2rem}
              h1{color:#fff;font-size:1.5rem}
              p{margin:.5rem 0}
            </style></head>
            <body>
              <div>
                <p style="font-size:3rem">📡</p>
                <h1>Pas de connexion</h1>
                <p>Reconnectez-vous au Wi-Fi du bureau</p>
                <p style="font-size:.8rem;margin-top:1rem">TechPlanner fonctionne sur réseau local</p>
                <button onclick="location.reload()" style="margin-top:1rem;background:#3b82f6;color:#fff;
                  border:none;padding:.75rem 1.5rem;border-radius:.75rem;cursor:pointer;font-size:.9rem">
                  Réessayer
                </button>
              </div>
            </body></html>`,
            { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
          );
        });
      })
  );
});
