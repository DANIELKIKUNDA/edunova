'use strict';

// Only the post-build generator fills this value. A plain Flutter build is
// deliberately unable to install an offline cache with unverified responses.
const MANIFEST = /* EDUNOVA_STATIC_MANIFEST */ null;
const SCOPE = new URL(self.registration.scope);
const PREFIX = 'edunova-static-shell-v2:' + SCOPE.pathname + ':';
const CACHE = MANIFEST && PREFIX + MANIFEST.version;
const files = new Map();
if (MANIFEST) {
  if (!/^[a-f0-9]{64}$/.test(MANIFEST.version)) throw new Error('Invalid shell version');
  for (const item of MANIFEST.files) {
    // Exact relative build paths; no decoded traversal, query, or origin changes.
    if (!/^[A-Za-z0-9_-][A-Za-z0-9._-]*(\/[A-Za-z0-9_-][A-Za-z0-9._-]*)*$/.test(item.path) ||
        !/^[a-f0-9]{64}$/.test(item.sha256) || !Number.isSafeInteger(item.bytes) ||
        item.bytes <= 0) throw new Error('Invalid static shell entry');
    const url = new URL(item.path, SCOPE);
    if (url.origin !== SCOPE.origin || !url.pathname.startsWith(SCOPE.pathname) ||
        files.has(url.href)) throw new Error('Invalid shell scope');
    files.set(url.href, item);
  }
}

async function verifyBody(response, item) {
  const bytes = await response.clone().arrayBuffer();
  if (bytes.byteLength !== item.bytes) throw new Error('Static shell size mismatch');
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
  if (hex !== item.sha256) throw new Error('Static shell integrity mismatch');
  return response;
}

function ownedVersionCache(name) {
  return name.startsWith(PREFIX) && /^[a-f0-9]{64}$/.test(name.slice(PREFIX.length));
}

async function verifiedResponse(url, item) {
  // The shell is public. Never send a session cookie, authorization header,
  // redirect into a login page, or rely on the browser HTTP cache.
  const response = await fetch(url, {
    credentials: 'omit', redirect: 'error', cache: 'no-store',
    mode: 'same-origin', method: 'GET',
  });
  if (response.status !== 200 || response.redirected ||
      response.type !== 'basic' || response.url !== url) {
    throw new Error('Static shell HTTP verification failed');
  }
  const contentType = (response.headers.get('content-type') || '').toLowerCase();
  if ((item.path.endsWith('.wasm') && !contentType.startsWith('application/wasm')) ||
      (item.path.endsWith('.js') && !/^(application|text)\/(javascript|ecmascript)/.test(contentType)) ||
      (item.path.endsWith('.html') && !contentType.startsWith('text/html'))) {
    throw new Error('Static shell MIME mismatch');
  }
  return verifyBody(response, item);
}

async function reuseOrDownload(url, item, oldCaches) {
  // Reuse from the previous public shell only after checking the *new* hash.
  // Unchanged engine/fonts/code need not be downloaded again on each release.
  for (const old of oldCaches) {
    try {
      const previous = await old.match(url);
      if (previous && previous.type === 'basic' && previous.url === url &&
          previous.status === 200 && !previous.redirected) {
        return await verifyBody(previous, item);
      }
    } catch (_) {
      // Changed or corrupt previous bytes must be verified from the network.
    }
  }
  return verifiedResponse(url, item);
}

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    if (!MANIFEST || !CACHE || !files.has(new URL('index.html', SCOPE).href)) {
      throw new Error('EduNova offline shell was not finalized');
    }
    // Cache names are content-addressed and scoped. No skipWaiting: existing
    // clients finish their work with their current, coherent shell. A candidate
    // that fails any download or verification never activates.
    const priorNames = (await caches.keys()).filter(name => ownedVersionCache(name) && name !== CACHE);
    const oldCaches = await Promise.all(priorNames.map(name => caches.open(name)));
    const cache = await caches.open(CACHE);
    try {
      // Sequential validation limits temporary RAM on modest phones.
      for (const [url, item] of files) {
        await cache.put(url, await reuseOrDownload(url, item, oldCaches));
      }
    } catch (error) {
      await caches.delete(CACHE);
      throw error;
    }
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    if (!CACHE) throw new Error('Unfinalized offline shell');
    // Only this registration's old version caches may be removed. CacheStorage
    // is origin-wide; unrelated or personal caches are deliberately untouched.
    for (const name of await caches.keys()) {
      if (ownedVersionCache(name) && name !== CACHE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (!CACHE || request.method !== 'GET' ||
      request.headers.has('authorization') || request.headers.has('range')) return;
  const url = new URL(request.url);
  if (url.origin !== SCOPE.origin || url.search || !url.pathname.startsWith(SCOPE.pathname)) return;

  // Flutter uses hash routes. Only the registration's root document and exact
  // build paths are eligible. Never cache /v1, arbitrary navigation, uploads,
  // course data, API responses, user records, or cross-origin calls.
  const isRoot = request.mode === 'navigate' &&
    (url.pathname === SCOPE.pathname || url.pathname === new URL('index.html', SCOPE).pathname);
  const key = isRoot ? new URL('index.html', SCOPE).href : url.href;
  const item = files.get(key);
  if (!item) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const stored = await cache.match(key);
    if (stored) return stored;
    // Storage may have been evicted. Restore only a byte-identical public
    // asset, never a different release or an arbitrary network response.
    try {
      const response = await verifiedResponse(key, item);
      await cache.put(key, response.clone());
      return response;
    } catch (_) {
      if (isRoot) {
        const fallback = await cache.match(new URL('offline.html', SCOPE).href);
        if (fallback) return fallback;
      }
      return Response.error();
    }
  })());
});
