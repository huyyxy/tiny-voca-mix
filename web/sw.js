// The Pages build replaces these with the hash and file sizes of this release.
const prefix = 'vivian-pages-' + self.registration.scope + '-';
const cacheName = prefix + '__VERSION__';
const sizes = /* FILE SIZES */ {};
const packed = typeof DecompressionStream === 'function' ? /* PACKED SIZES */ {} : {};
const urls = new Set(Object.keys(sizes).map(path => new URL(path, self.registration.scope).href));
const index = new URL('index.html', self.registration.scope).href;
const total = Object.entries(sizes).reduce((sum, [path, size]) => sum + (packed[path] || size), 0);
let received = 0;
let lastReport = -Infinity;

function progress() {
  return {type: 'download-progress', received, total};
}

async function reportProgress(force = false) {
  const now = performance.now();
  if (!force && now - lastReport < 120) return;
  lastReport = now;
  const clients = await self.clients.matchAll({type: 'window', includeUncontrolled: true});
  for (const client of clients) {
    if (client.url.startsWith(self.registration.scope)) client.postMessage(progress());
  }
}

// A second tab may join an installation after the download has already started.
self.addEventListener('message', event => {
  if (event.data?.type === 'get-download-progress') event.source?.postMessage(progress());
});

async function cacheFile(cache, url, signal) {
  const path = url.slice(self.registration.scope.length);
  const compressed = Object.hasOwn(packed, path);
  const response = await fetch(compressed ? url + '.pack' : url, {cache: 'reload', signal});
  if (!response.ok || !response.body) throw Error('Download failed: ' + url);
  const counted = response.body.pipeThrough(new TransformStream({
    async transform(chunk, controller) {
      received += chunk.byteLength;
      controller.enqueue(chunk);
      await reportProgress();
    }
  }));
  const contentTypes = {wasm: 'application/wasm', js: 'text/javascript', mjs: 'text/javascript',
                        wav: 'audio/wav', json: 'application/json'};
  const headers = new Headers(response.headers);
  headers.delete('content-encoding');
  headers.set('content-length', sizes[path]);
  if (compressed) headers.set('content-type', contentTypes[path.split('.').pop()] || 'application/octet-stream');
  const body = compressed ? counted.pipeThrough(new DecompressionStream('gzip')) : counted;
  await cache.put(url, new Response(body, {headers}));
}

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    const abort = new AbortController();
    try {
      await Promise.all([...urls].map(url => cacheFile(cache, url, abort.signal)));
      await reportProgress(true);
    } catch (error) {
      abort.abort();
      await caches.delete(cacheName);
      throw error;
    }
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(prefix) && key !== cacheName) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  url.search = '';
  const key = url.href === self.registration.scope ? index : url.href;
  if (!urls.has(key)) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    return await cache.match(key) || fetch(event.request);
  })());
});
