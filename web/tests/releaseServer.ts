import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, resolve } from "node:path";

interface Asset {
  path: string;
  sha256: string;
  bytes: number;
}

interface Inventory {
  schema_version: 1;
  release_id: string;
  assets: Asset[];
}

const types: Record<string, string> = {
  ".html": "text/html", ".js": "application/javascript", ".mjs": "application/javascript",
  ".css": "text/css", ".json": "application/json", ".wasm": "application/wasm",
};

const hash = (body: Buffer | string): string => createHash("sha256").update(body).digest("hex");
const record = (path: string, body: Buffer): Asset => ({ path, sha256: hash(body), bytes: body.length });

export async function releaseServer(base: string) {
  const root = resolve(process.cwd(), "dist");
  const inventory: Inventory = JSON.parse(readFileSync(resolve(root, "site-manifest.json"), "utf8"));
  const initial = new Map(inventory.assets.map(({ path }) => [path, readFileSync(resolve(root, path))]));
  initial.set("site-manifest.json", Buffer.from(JSON.stringify(inventory)));
  let active = initial;
  let unavailable: string | undefined;
  let corrupted: string | undefined;
  let stalled: string | undefined;
  const requests: string[] = [];
  const server = createServer((request, response) => {
    const pathname = new URL(request.url ?? "/", "http://127.0.0.1").pathname;
    if (pathname === "/observer") {
      response.writeHead(200, { "Content-Type": "text/html" }).end("<!doctype html><title>Observer</title>");
      return;
    }
    const name = pathname === base ? "index.html" : pathname.slice(base.length);
    requests.push(name);
    const body = pathname.startsWith(base) && name !== unavailable ? active.get(name) : undefined;
    if (!body) {
      response.writeHead(404).end();
      return;
    }
    const output = name === corrupted ? Buffer.concat([Buffer.from([body[0] ^ 1]), body.subarray(1)]) : body;
    response.writeHead(200, {
      "Cache-Control": "no-store",
      "Content-Type": types[extname(name)] ?? "application/octet-stream",
      "Content-Length": body.length,
    });
    if (name === stalled) response.flushHeaders();
    else response.end(request.method === "HEAD" ? undefined : output);
  });
  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  if (address === null || typeof address === "string") throw new Error("Release server requires a TCP address");

  return {
    origin: `http://127.0.0.1:${address.port}`,
    release: inventory.release_id,
    requests,
    hide(path: string | undefined): void { unavailable = path; },
    corrupt(path: string | undefined): void { corrupted = path; },
    stall(path: string | undefined): void { stalled = path; },
    upgrade(): string {
      const releaseId = hash(`successor:${inventory.release_id}`).slice(0, inventory.release_id.length);
      const next = new Map(initial);
      const sourcePath = "source/manifest.json";
      const runtimePath = "runtime/manifest.json";
      const source = initial.get(sourcePath);
      const runtime = initial.get(runtimePath);
      const worker = initial.get("sw.js");
      if (!source || !runtime || !worker) throw new Error("Production release is missing metadata or the service worker");
      const newSource = Buffer.from(source.toString().replace(inventory.release_id, releaseId));
      const newRuntime = Buffer.from(runtime.toString().replace(/^\{/, '{"updateProbe":true,'));
      next.set(sourcePath, newSource);
      next.set(runtimePath, newRuntime);
      const integrity = (bytes: Buffer) => `sha256-${createHash("sha256").update(bytes).digest("base64")}`;
      for (const [path, bytes] of initial) {
        if (path.startsWith("assets/") && path.endsWith(".js")) {
          next.set(path, Buffer.from(bytes.toString().replaceAll(inventory.release_id, releaseId)
            .replaceAll(integrity(source), integrity(newSource)).replaceAll(integrity(runtime), integrity(newRuntime))));
        }
      }
      const assets = inventory.assets.filter((asset) => asset.path !== "sw.js").map(({ path }) => {
        const bytes = next.get(path);
        if (!bytes) throw new Error(`Production release is missing ${path}`);
        return record(path, bytes);
      });
      const script = worker.toString();
      const templateStart = script.indexOf("// The build prefixes");
      if (templateStart < 0) throw new Error("Production service worker is missing its template");
      const version = hash(releaseId);
      const workerBody = Buffer.from(`const CACHE_VERSION = "${version}";\nconst RELEASE = ${JSON.stringify({ releaseId, assets })};\n${script.slice(templateStart)}`);
      next.set("sw.js", workerBody);
      next.set("site-manifest.json", Buffer.from(JSON.stringify({
        schema_version: 1, release_id: releaseId, assets: [...assets, record("sw.js", workerBody)],
      })));
      active = next;
      return releaseId;
    },
    close(): Promise<void> {
      server.closeAllConnections();
      return new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
    },
  };
}
