import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig } from "vite";

function staged(name: string): Buffer {
  return readFileSync(new URL(`./public/${name}`, import.meta.url));
}

const integrity = (bytes: Buffer): string => `sha256-${createHash("sha256").update(bytes).digest("base64")}`;
const source = staged("source/manifest.json");
const manifest: { release_id: string } = JSON.parse(source.toString());
const runtime = staged("runtime/manifest.json");
const metadata: { corePath: string } = JSON.parse(runtime.toString());

export default defineConfig({
  base: process.env.LAB_BASE_PATH ?? "/",
  define: {
    __LAB_RELEASE_ID__: JSON.stringify(manifest.release_id),
    __LAB_SOURCE_INTEGRITY__: JSON.stringify(integrity(source)),
    __LAB_MAP_INTEGRITY__: JSON.stringify(integrity(staged("source/source-map.json"))),
    __LAB_RUNTIME_INTEGRITY__: JSON.stringify(integrity(runtime)),
    __LAB_CORE_INTEGRITY__: JSON.stringify(integrity(staged(metadata.corePath))),
  },
  build: { emptyOutDir: true, manifest: true },
  worker: { format: "es" },
});
