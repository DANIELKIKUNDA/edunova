/* Real Chromium restart with a finalized Flutter release in a disposable copy.
 * No real API/customer account, authentication material or course content.
 */
const { test, expect, chromium } = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const http = require('node:http');
const { spawnSync } = require('node:child_process');

const repo = path.resolve(__dirname, '../..');
const built = path.join(repo, 'apps/mobile/build/web');
const generator = path.join(repo, 'apps/mobile/tool/finalize_offline_shell.py');
const mime = new Map([
  ['.html', 'text/html; charset=utf-8'], ['.js', 'application/javascript'],
  ['.json', 'application/json'], ['.wasm', 'application/wasm'],
  ['.ttf', 'font/ttf'], ['.otf', 'font/otf'], ['.png', 'image/png'],
  ['.svg', 'image/svg+xml'],
]);
const shaManifest = directory => {
  const match = fs.readFileSync(path.join(directory, 'sw.js'), 'utf8').match(/^const MANIFEST = (\{.*\});$/m);
  if (!match) throw new Error('Flutter release shell was not finalized');
  return JSON.parse(match[1]);
};
function versionCopy(source, target, marker, corrupt = false) {
  fs.cpSync(source, target, { recursive: true });
  const file = path.join(target, 'version.json');
  const version = JSON.parse(fs.readFileSync(file, 'utf8'));
  fs.writeFileSync(file, JSON.stringify({ ...version, offline_test_version: marker }));
  const result = spawnSync('python3', [generator, '--build', target], { encoding: 'utf8' });
  if (result.status !== 0) throw new Error(result.stderr || result.stdout);
  if (corrupt) fs.appendFileSync(file, '\ncorrupted after finalization\n');
  return shaManifest(target);
}
async function firstFrame(page) {
  await page.waitForFunction(() => !document.getElementById('opening') &&
    !!document.querySelector('flt-glass-pane, flutter-view'), null, { timeout: 90000 });
}
async function ready(page) {
  await expect.poll(() => page.evaluate(async () => {
    if (!navigator.serviceWorker.controller) return false;
    const registration = await navigator.serviceWorker.getRegistration();
    return registration?.active?.state === 'activated' &&
      registration.active.scriptURL.endsWith('/sw.js');
  }), { timeout: 90000 }).toBe(true);
}
async function waitForCandidate(page) {
  return await page.evaluate(async () => {
    const registration = await navigator.serviceWorker.ready;
    return await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Candidate worker did not reach a terminal install state')), 90000);
      function observe(worker) {
        if (!worker) return;
        const check = () => {
          if (['redundant', 'installed', 'activated'].includes(worker.state)) {
            clearTimeout(timer);
            resolve(worker.state);
          }
        };
        worker.addEventListener('statechange', check);
        check();
      }
      registration.addEventListener('updatefound', () => observe(registration.installing), { once: true });
      registration.update().then(() => {
        observe(registration.installing || registration.waiting);
      }).catch(error => {
        clearTimeout(timer);
        reject(error);
      });
    });
  });
}

test('static shell boots after browser restart offline and rejects partial updates', async ({}, testInfo) => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'edunova-pwa-shell-'));
  const original = path.join(tmp, 'original');
  fs.cpSync(built, original, { recursive: true });
  const originalManifest = shaManifest(original);
  const broken = path.join(tmp, 'broken');
  const brokenManifest = versionCopy(original, broken, 'broken', true);
  const next = path.join(tmp, 'next');
  const nextManifest = versionCopy(original, next, 'next');
  let directory = original;
  let blockNetwork = false;
  let blockedHits = 0;
  const serverHits = new Map();
  const server = http.createServer((request, response) => {
    if (blockNetwork) {
      blockedHits++;
      response.writeHead(503, { 'Cache-Control': 'no-store' });
      response.end('offline fixture');
      return;
    }
    let requestPath;
    try { requestPath = decodeURIComponent(new URL(request.url, 'http://localhost').pathname); }
    catch (_) { response.writeHead(400); response.end(); return; }
    serverHits.set(requestPath, (serverHits.get(requestPath) || 0) + 1);
    if (requestPath === '/v1/pwa-shell-probe' ||
        (requestPath === '/version.json' && request.headers.authorization)) {
      response.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      response.end(JSON.stringify({ fixture: 'network-only-private-canary' }));
      return;
    }
    const relative = requestPath === '/' ? 'index.html' : requestPath.slice(1);
    const file = path.resolve(directory, relative);
    if (!file.startsWith(directory + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      response.writeHead(404, { 'Cache-Control': 'no-store' }); response.end(); return;
    }
    response.writeHead(200, {
      'Content-Type': mime.get(path.extname(file)) || 'application/octet-stream',
      'Cache-Control': 'no-store',
    });
    fs.createReadStream(file).pipe(response);
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const profile = path.join(tmp, 'profile');
  const executablePath = process.env.EDUNOVA_ROBOT_CHROME_EXECUTABLE;
  const launch = () => chromium.launchPersistentContext(profile, {
    ...(executablePath ? { executablePath } : { channel: 'chrome' }),
    headless: true, viewport: { width: 390, height: 844 },
    serviceWorkers: 'allow', locale: 'fr-FR',
  });
  const cacheName = manifest => 'edunova-static-shell-v2:/:' + manifest.version;
  let context;
  try {
    context = await launch();
    let page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await firstFrame(page);
    await ready(page);
    const initialCacheFiles = await page.evaluate(async name => {
      const c = await caches.open(name);
      return (await c.keys()).map(request => new URL(request.url).pathname.slice(1)).sort();
    }, cacheName(originalManifest));
    expect(initialCacheFiles).toEqual(originalManifest.files.map(file => file.path).sort());
    expect(await page.evaluate(async () => (await fetch('/v1/pwa-shell-probe', { cache: 'no-store' })).json()))
      .toEqual({ fixture: 'network-only-private-canary' });
    expect(await page.evaluate(async () =>
      (await fetch('/version.json', { headers: { Authorization: 'Bearer fictitious-canary' }, cache: 'no-store' })).json()))
      .toEqual({ fixture: 'network-only-private-canary' });
    await page.evaluate(async () => {
      // Unrelated origin cache must not be removed by version housekeeping.
      const other = await caches.open('edunova-independent-fixture-cache');
      await other.put('/sentinel', new Response('unrelated'));
    });

    // Close the entire Chromium process (not only the page), and reopen the
    // same isolated profile while requests are blocked at both browser and server.
    await context.close();
    context = null;
    blockNetwork = true;
    context = await launch();
    await context.setOffline(true);
    page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await firstFrame(page);
    await ready(page);
    expect(await page.evaluate(async () => {
      try { await fetch('/v1/pwa-shell-probe', { cache: 'no-store' }); return false; }
      catch (_) { return true; }
    })).toBe(true);
    expect(await page.evaluate(async () => {
      try { await fetch('/version.json', { headers: { Authorization: 'Bearer fictitious-canary' }, cache: 'no-store' }); return false; }
      catch (_) { return true; }
    })).toBe(true);
    expect(blockedHits).toBe(0);
    await page.screenshot({ path: testInfo.outputPath('offline-cold-restart.png') });

    // Restore connectivity, offer a manifest whose final asset has been
    // tampered with, and prove that the existing shell survives.
    blockNetwork = false;
    await context.setOffline(false);
    const beforeUpdateEngine = serverHits.get('/canvaskit/canvaskit.wasm') || 0;
    const beforeUpdateMain = serverHits.get('/main.dart.js') || 0;
    directory = broken;
    expect(await waitForCandidate(page)).toBe('redundant');
    expect(await page.evaluate(() => caches.keys())).toContain(cacheName(originalManifest));
    expect(await page.evaluate(() => caches.keys())).not.toContain(cacheName(brokenManifest));
    expect(await page.evaluate(async () => (await (await fetch('/version.json')).json()).offline_test_version)).toBeUndefined();
    directory = next;
    expect(await waitForCandidate(page)).toBe('installed');
    expect(await page.evaluate(() => caches.keys())).toContain(cacheName(nextManifest));
    // Both candidate versions changed only version.json; reused bytes must
    // be integrity-checked without any redundant code or engine transfer.
    expect(serverHits.get('/canvaskit/canvaskit.wasm') || 0).toBe(beforeUpdateEngine);
    expect(serverHits.get('/main.dart.js') || 0).toBe(beforeUpdateMain);
    // Existing page still uses the coherent old release until it closes.
    expect(await page.evaluate(async () => (await (await fetch('/version.json')).json()).offline_test_version)).toBeUndefined();

    await context.close();
    context = null;
    context = await launch();
    page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await ready(page);
    await expect.poll(() => page.evaluate(async ({ old, next }) => {
      const names = await caches.keys();
      return names.includes(next) && !names.includes(old);
    }, { old: cacheName(originalManifest), next: cacheName(nextManifest) }), { timeout: 90000 }).toBe(true);
    expect(await page.evaluate(async () => (await (await fetch('/version.json')).json()).offline_test_version)).toBe('next');
    expect(await page.evaluate(() => caches.keys())).toContain('edunova-independent-fixture-cache');
    await firstFrame(page);
    const nextFiles = await page.evaluate(async name => {
      const c = await caches.open(name);
      return (await c.keys()).map(request => new URL(request.url).pathname.slice(1)).sort();
    }, cacheName(nextManifest));
    expect(nextFiles).toEqual(nextManifest.files.map(file => file.path).sort());
    await context.close();
    context = null;
    blockNetwork = true;
    context = await launch();
    await context.setOffline(true);
    page = context.pages()[0] || await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await firstFrame(page);
    await ready(page);
    expect(await page.evaluate(async () => (await (await fetch('/version.json')).json()).offline_test_version)).toBe('next');
    expect(blockedHits).toBe(0);
    await page.screenshot({ path: testInfo.outputPath('offline-updated-restart.png') });
    const evidence = testInfo.outputPath('shell-build-versions.json');
    fs.writeFileSync(evidence, JSON.stringify({
      original: originalManifest.version, rejected: brokenManifest.version,
      updated: nextManifest.version, files: initialCacheFiles.length,
      bytes: originalManifest.bytes, blockedHits,
      updateEngineTransfers: (serverHits.get('/canvaskit/canvaskit.wasm') || 0) - beforeUpdateEngine,
      updateMainTransfers: (serverHits.get('/main.dart.js') || 0) - beforeUpdateMain,
    }, null, 2));
    await testInfo.attach('shell-build-versions', { path: evidence, contentType: 'application/json' });
  } finally {
    if (context) await context.close();
    server.closeAllConnections?.();
    await new Promise(resolve => server.close(resolve));
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
