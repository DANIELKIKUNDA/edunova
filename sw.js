'use strict';

// Only the post-build generator fills this value. A plain Flutter build is
// deliberately unable to install an offline cache with unverified responses.
const MANIFEST = {"bytes":20196902,"files":[{"bytes":1184,"path":"assets/AssetManifest.bin","sha256":"d983927c8057b21902aaf64d0f809d0b9a9551a56ab868a95686d18a91d642e3"},{"bytes":1582,"path":"assets/AssetManifest.bin.json","sha256":"58e88a09a874a0a35931330b076703976080af06567136caeca8200bff4c8712"},{"bytes":610,"path":"assets/FontManifest.json","sha256":"fee59bf7fe6200f7573d07fa0e0fbf5a5412d8ea070d90155cb70739a864a5ae"},{"bytes":1465100,"path":"assets/NOTICES","sha256":"ab1bac544fcdce6cfff922c2691a08cabc07d47c6c3017e82638bdee7cf81070"},{"bytes":753420,"path":"assets/assets/branding/app_icon.png","sha256":"4a8ec2468510d1c75d58ba8ee7ea1ab3c44dd311a6462f0ca5d37f37a6cbe5d3"},{"bytes":1314020,"path":"assets/assets/branding/edunova_logo_official.png","sha256":"eaf45a280062f6f2bcd2c785cc505650f5c507b8516cfe5cfcab5a64e71c9597"},{"bytes":171480,"path":"assets/assets/fonts/Roboto-Black.ttf","sha256":"3872e9b39760a1b59ac1e192633dbb3b58e595b4d423930ac7ded525e9ae25e0"},{"bytes":170760,"path":"assets/assets/fonts/Roboto-Bold.ttf","sha256":"7d0b991ee3e0be7af01ad7ea8cd2beea6c00a25e679a0226b6737f079aafff86"},{"bytes":174952,"path":"assets/assets/fonts/Roboto-BoldItalic.ttf","sha256":"a4bcac14f419a97de0917198a4bc51c3ed4fc4a3db9f68a5102f23664ee01354"},{"bytes":173932,"path":"assets/assets/fonts/Roboto-Italic.ttf","sha256":"5fce8b6f8ba9f4d19f0d535e241d56a2b8e72bb07e7df711d968d092ef7f9fca"},{"bytes":172064,"path":"assets/assets/fonts/Roboto-Medium.ttf","sha256":"f205cc511821ea56078a105557fcea6253129404d411c997e1866fbd006abb68"},{"bytes":171676,"path":"assets/assets/fonts/Roboto-Regular.ttf","sha256":"79e851404657dac2106b3d22ad256d47824a9a5765458edb72c9102a45816d95"},{"bytes":11358,"path":"assets/assets/fonts/Roboto_LICENSE.txt","sha256":"cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"},{"bytes":58424,"path":"assets/fonts/MaterialIcons-Regular.otf","sha256":"412b3fae650ced809a6e41dc35ed25bf1b03c8f95248960e2dab2917b8cd4668"},{"bytes":1472,"path":"assets/packages/cupertino_icons/assets/CupertinoIcons.ttf","sha256":"3d90c370aa4cf00dc57ee2b902f6652147c0f81e03e483df584a9c08b1687c9d"},{"bytes":8890,"path":"assets/packages/material_ui/shaders/ink_sparkle.frag","sha256":"2dca5ab93d4ec29e963f996f3916320ba60825e9537dfb149a68008c7a16b026"},{"bytes":8890,"path":"assets/shaders/ink_sparkle.frag","sha256":"2dca5ab93d4ec29e963f996f3916320ba60825e9537dfb149a68008c7a16b026"},{"bytes":6737,"path":"assets/shaders/stretch_effect.frag","sha256":"ab412f07a5b9b50b67a885b24dbe16929738ae28630407d6490c924caf0a3220"},{"bytes":86987,"path":"canvaskit/canvaskit.js","sha256":"bb559f6080c7d312ac2a912b4abec9f68ff3d3022d4a603c7796b9b31460642b"},{"bytes":7284602,"path":"canvaskit/canvaskit.wasm","sha256":"fbed517a43e82452404446683f00f2e876d835aed84410695759e67b6bb01cd3"},{"bytes":357220,"path":"drift_worker.js","sha256":"df0066e75363a9bed59a14eedbbded421c1f5910f8379812df164716aa2e6eed"},{"bytes":7058,"path":"favicon.png","sha256":"77e94bdd46de2ad3572edb2c849288a0b5aca3727dbd2bc67188d0701a903057"},{"bytes":12136,"path":"flutter.js","sha256":"2beb1ce6b159c71540aa66030af1d7964b6a92377cc78473745e02f97b74effe"},{"bytes":13212,"path":"flutter_bootstrap.js","sha256":"494708a9fa91a453129bfbc9c866be857188c59c6e0a54adc7c95ee743293a03"},{"bytes":43514,"path":"icons/Icon-192.png","sha256":"b6c80dd7cef613aa73cbddb16be529efaff221ca2d248bfebd95954a58113c25"},{"bytes":239284,"path":"icons/Icon-512.png","sha256":"fba225c8d8ed3931ae5bd1ccd2fc008bd8248b8912f7cd4da52f195b7c800757"},{"bytes":3166,"path":"index.html","sha256":"32b09711240e99db2e47935d24180c1d5c7854d142ba70cb5ed441f7ad8d04cb"},{"bytes":6733456,"path":"main.dart.js","sha256":"01fbceb14d36a519b6828010cdede129ef9b175a4250ac8a6099c5a0c14a3ae4"},{"bytes":519,"path":"manifest.json","sha256":"8e63cf0d3ae221dc8e02ab631bab9efa5cc411ea813328fb89e8100451e52bcf"},{"bytes":422,"path":"offline.html","sha256":"2a18d2f6fc79c066dcc79c10ca5df7d3ef9fc1abe770a8a997d956660885424f"},{"bytes":748686,"path":"sqlite3.wasm","sha256":"13d3f11d05b39ba0618a7115fb41640a5d48b6300f5d3f325f554b42bd6688a4"},{"bytes":89,"path":"version.json","sha256":"1a66d350663237d7d69972921aabc77be88d1926a9cca153612e3d9ddebedba5"}],"version":"6d6cb6a084e11d3a9255d2b46ff156c1d5a8c4db42048fd4526e61a3a2c9c558"};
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
