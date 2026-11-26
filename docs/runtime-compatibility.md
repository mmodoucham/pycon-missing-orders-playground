# Browser Python runtime

The lab targets CPython 3.12 locally. The pinned Pyodide 0.27.7 distribution embeds CPython 3.12.7. The parity check ran the same Python source and configuration in local CPython 3.12.8 and in Chromium. Both returned `{"order_count":1,"total":25}`. [Pyodide 0.27.7 deployment documentation](https://pyodide.org/en/0.27.7/usage/downloading-and-deploying.html)

## Build and verify

Use Python 3.12 and Node.js 20.19+ or 22.12+ in a version supported by Vite. Playwright requires its pinned Chromium installation.

```sh
npm --prefix web ci
npm --prefix web exec -- playwright install chromium
LAB_BASE_PATH=/workshop/lab/ npm --prefix web run build
npm --prefix web test -- --grep runtime
uv run pytest tests/integration/test_runtime_parity.py
```

Install all three pinned browsers to run the browser matrix.

```sh
npm --prefix web exec -- playwright install chromium firefox webkit
LAB_TEST_BROWSERS=chromium,firefox,webkit npm --prefix web test -- --workers=2
```

On macOS, matrix runs that include Firefox use a temporary application-data directory through `CFFIXED_USER_HOME`. The npm test wrapper scopes this setting to the test subprocess and removes the directory when it exits.

Serve `web/dist` under the build's `LAB_BASE_PATH`, which defaults to `/`. The host must support GET and HEAD and serve `.wasm` as `application/wasm`. The tests use the production build at `/workshop/lab/` and a local preview server. The runtime, standard library and Python source archive all come from the app origin.

The worker imports Python source from the staged ZIP on its module search path. The packaging script builds the ZIP from `src/smallteams` and the temporary parity fixture. `runtime/manifest.json` lists the Pyodide and Python versions, paths, file sizes and SHA-256 hashes. Its release ID hashes the asset records. The runtime directory includes the Pyodide version, and the core archive path includes its content hash.

The Vite build binds the source release, source map, runtime manifest and Python archive to the UI using the staged files. The browser checks their integrity on the first visit, including before offline setup completes. If a deployment changes those files mid-load, reload the page to pick up one complete release. Development uses the metadata staged by `npm --prefix web run dev`.

The story renders before Pyodide starts. The worker checks the WebAssembly URL and MIME type before Pyodide loads it because the pinned loader can leave initialization pending after a failed WebAssembly request. The page offers Retry after startup errors or a 30-second timeout. Retry starts a fresh worker.

## Startup measurements

Measurements used Chromium Headless Shell 153.0.8010.12 on a MacBook Air with Apple M3, 16 GB RAM and macOS 27.2. A local static server limited aggregate response bodies to 10 Mbps without added latency or HTTP compression. Each measurement ran from navigation to **Python ready**, using a fresh Chromium cache for the cold visit and visiting again in the same browser profile for the cached visit.

In standard on-disk Chromium profiles, cold visits transferred about 13.86 MB and reached ready in 13.4–14.5 seconds. Cached visits reached ready in 1.8–2.4 seconds. The browser reused the cached 10.11 MB WebAssembly response body and sent a HEAD request to check availability.

In off-the-record Playwright contexts, cached visits took about 9.9–10.9 seconds and fetched the WebAssembly binary again despite the server advertising a fresh cache lifetime. That exceeds the 5-second cached target for this browser mode. The conference release needs delivery and cache testing on the final static host, including on a representative phone.
