// The build prefixes this file with the release identity and expected asset hashes.
const scope = new URL(self.registration.scope);
const urlFor = (path) => new URL(path, scope).href;
const cachePrefix = `missing-orders:${scope.pathname}:`;
const contentType = (response) => response.headers.get("content-type")?.split(";")[0];
const cacheName = `${cachePrefix}${RELEASE.releaseId}:${CACHE_VERSION}`;
const assetsByUrl = new Map(RELEASE.assets.map((asset) => [urlFor(asset.path), asset]));
const inventoryUrl = urlFor("site-manifest.json");
const workerUrl = urlFor("sw.js");

async function digest(bytes) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function matches(response, asset) {
  if (!response?.ok) return false;
  if (asset.path.endsWith(".wasm") && contentType(response) !== "application/wasm") return false;
  const bytes = await response.clone().arrayBuffer();
  return bytes.byteLength === asset.bytes && await digest(bytes) === asset.sha256;
}

function head(response) {
  return new Response(null, { status: response.status, headers: response.headers });
}

async function expectedWorker(inventory) {
  if (!inventory?.ok) return undefined;
  const manifest = await inventory.clone().json();
  if (
    manifest?.schema_version !== 1 || manifest.release_id !== RELEASE.releaseId
    || !Array.isArray(manifest.assets) || manifest.assets.length !== RELEASE.assets.length + 1
  ) return undefined;
  const otherAssets = manifest.assets.slice(0, -1);
  if (!otherAssets.every((asset, index) => (
    asset?.path === RELEASE.assets[index].path && asset.sha256 === RELEASE.assets[index].sha256
    && asset.bytes === RELEASE.assets[index].bytes
  ))) return undefined;
  const worker = manifest.assets.at(-1);
  if (worker?.path !== "sw.js" || typeof worker.sha256 !== "string" || !/^[0-9a-f]{64}$/.test(worker.sha256)
    || !Number.isSafeInteger(worker.bytes) || worker.bytes <= 0) return undefined;
  return worker;
}

async function download(asset, signal) {
  const response = await fetch(urlFor(asset.path), { cache: "no-cache", redirect: "error", signal });
  if (!await matches(response, asset)) throw new Error(`Invalid release asset: ${asset.path}`);
  return response;
}

async function revalidateRuntime(asset) {
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 2_000);
  try {
    return await download(asset, controller.signal);
  } finally {
    clearTimeout(deadline);
  }
}

async function installRelease(repairExisting = false) {
  const inventory = await fetch(inventoryUrl, { cache: "no-cache", redirect: "error" });
  const worker = await expectedWorker(inventory);
  if (!worker) throw new Error("The site inventory does not match this release");
  const workerResponse = await download(worker);
  if (!(await workerResponse.clone().text()).startsWith(`const CACHE_VERSION = "${CACHE_VERSION}";\n`)) {
    throw new Error("The service worker does not match this release");
  }
  const cache = await caches.open(cacheName);
  try {
    for (const asset of RELEASE.assets) {
      const url = urlFor(asset.path);
      if (repairExisting && await matches(await cache.match(url), asset)) continue;
      await cache.put(url, await download(asset));
    }
    await cache.put(workerUrl, workerResponse);
    await cache.put(inventoryUrl, inventory);
  } catch (error) {
    if (!repairExisting) await caches.delete(cacheName);
    throw error;
  }
}

async function releaseCache() {
  return await caches.has(cacheName) ? caches.open(cacheName) : undefined;
}

async function allAssetsPresent() {
  const cache = await releaseCache();
  if (!cache) return false;
  const worker = await expectedWorker(await cache.match(inventoryUrl));
  if (!worker || !await matches(await cache.match(workerUrl), worker)) return false;
  for (const asset of RELEASE.assets) {
    if (!await matches(await cache.match(urlFor(asset.path)), asset)) return false;
  }
  return true;
}

self.addEventListener("install", (event) => event.waitUntil(installRelease()));
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const obsolete = (await caches.keys()).filter(
      (name) => name.startsWith(cachePrefix) && name !== cacheName,
    );
    await Promise.all(obsolete.map((name) => caches.delete(name)));
    await self.clients.claim();
  })());
});

self.addEventListener("message", (event) => {
  const port = event.ports[0];
  if (!port || event.data?.kind !== "offline-status") return;
  if (event.data.releaseId !== RELEASE.releaseId) {
    port.postMessage(false);
    return;
  }
  event.waitUntil(checkOffline(event.data.repair).then((ready) => port.postMessage(ready), () => port.postMessage(false)));
});

let repair;
async function checkOffline(shouldRepair) {
  if (await allAssetsPresent()) return true;
  if (!shouldRepair) return false;
  // Only repair alongside other requests for this same worker revision.
  repair ??= installRelease(true).finally(() => { repair = undefined; });
  await repair;
  return allAssetsPresent();
}

async function serveAsset(request, url, asset, navigation) {
  let cache;
  let cached;
  try {
    cache = await releaseCache();
    cached = await cache?.match(url);
  } catch {
    // Storage may be unavailable. The server can still supply matching bytes.
  }
  const revalidate = asset?.path === "runtime/manifest.json" && request.method === "GET";
  const validCached = cached && (!asset || await matches(cached, asset));
  if (validCached && !revalidate) {
    return request.method === "HEAD" ? head(cached) : cached;
  }
  if (asset) {
    try {
      // A reset revalidates the runtime manifest without changing this tab's release.
      const response = revalidate && validCached ? await revalidateRuntime(asset) : await download(asset);
      await cache?.put(url, response.clone()).catch(() => {});
      return request.method === "HEAD" ? head(response) : response;
    } catch {
      if (revalidate && validCached) return cached;
      if (navigation) {
        return new Response(
          "<!doctype html><html lang=en><meta charset=utf-8><title>Missing Orders Lab</title>"
          + "<h1>Missing Orders Lab</h1><p>This release is unavailable offline. Reconnect and reload to try again.</p>"
          + "<p lang='fr'>Cette version n’est pas disponible hors connexion. Reconnectez-vous et rechargez la page.</p><p><a href='recorded.html' lang='en'>Read the walkthrough</a> · <a href='recorded-fr.html' lang='fr'>Lire le guide en français</a></p></html>",
          { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } },
        );
      }
    }
  }
  return new Response("This release asset is unavailable.", { status: 503 });
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" && request.method !== "HEAD") return;
  const url = new URL(request.url);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const navigation = request.mode === "navigate" && url.pathname === scope.pathname;
  const key = navigation ? urlFor("index.html") : url.href;
  const asset = assetsByUrl.get(key);
  if (asset || key === inventoryUrl || key === workerUrl) {
    event.respondWith(serveAsset(request, key, asset, navigation));
  }
});
