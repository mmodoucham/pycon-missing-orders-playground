import { useI18n } from "../i18n";
import type { SourceRef } from "../chapters/catalog";
import { isJsonObject, type JsonValue } from "../runtime/protocol";

interface SourceFile {
  path: string;
  content: string;
}

export interface Sources {
  releaseId: string;
  files: Record<string, SourceFile>;
  events: Record<string, SourceRef>;
}

async function getSourceJson(file: string, integrity: string, signal: AbortSignal): Promise<JsonValue> {
  const response = await fetch(`${import.meta.env.BASE_URL}source/${file}`, {
    signal, integrity, cache: "no-cache",
  }).catch(() => { throw new Error("Could not load the source for this release. Reload the page and try again."); });
  if (!response.ok) throw new Error("Python source could not be loaded.");
  return response.json();
}

export async function loadSources(signal: AbortSignal): Promise<Sources> {
  const [manifest, map] = await Promise.all([
    getSourceJson("manifest.json", __LAB_SOURCE_INTEGRITY__, signal),
    getSourceJson("source-map.json", __LAB_MAP_INTEGRITY__, signal),
  ]);
  if (!isJsonObject(manifest) || manifest.schema_version !== 1 ||
      typeof manifest.release_id !== "string" || !Array.isArray(manifest.files) ||
      !isJsonObject(map) || map.schema_version !== 1 || !isJsonObject(map.events)) {
    throw new Error("The Python source index is invalid.");
  }
  if (manifest.release_id !== __LAB_RELEASE_ID__) {
    throw new Error("The Python source belongs to a different release. Reload the page and try again.");
  }
  const files = Object.fromEntries(manifest.files.map((item) => {
    if (!isJsonObject(item) || typeof item.path !== "string" || typeof item.content !== "string" ||
        typeof item.sha256 !== "string" || !/^[0-9a-f]{64}$/.test(item.sha256)) {
      throw new Error("A Python source file entry is invalid.");
    }
    return [item.path, { path: item.path, content: item.content }];
  }));
  const events = Object.fromEntries(Object.entries(map.events).map(([kind, item]) => {
    if (!isJsonObject(item) || typeof item.path !== "string" || typeof item.function !== "string" ||
        !/^[A-Za-z_][A-Za-z0-9_]*$/.test(item.function) ||
        !Object.hasOwn(files, item.path)) {
      throw new Error("A Python event source entry is invalid.");
    }
    return [kind, { path: item.path, function: item.function }];
  }));
  return { releaseId: manifest.release_id, files, events };
}

function sourceExcerpt(content: string, reference: SourceRef): { line: number; declaration: string; body: string } {
  const lines = content.split("\n");
  const name = new RegExp(`^ *(?:async )?(?:def|class) ${reference.function}(?:\\(|:)`);
  const start = lines.findIndex((line) => name.test(line));
  if (start < 0) return { line: 1, declaration: "", body: content };
  const indent = lines[start].length - lines[start].trimStart().length;
  let end = start + 1;
  // The source index points at declarations from the tested Python tree.
  while (end < lines.length) {
    const current = lines[end];
    if (current.trim() && current.length - current.trimStart().length <= indent && !/^[)\]]/.test(current.trim())) break;
    end++;
  }
  return { line: start + 1, declaration: lines[start], body: lines.slice(start + 1, end).join("\n").trimEnd() };
}

export function Source({
  sources, error, reference, choices, onSelect, onRetry,
}: {
  sources?: Sources;
  error?: string;
  reference: SourceRef;
  choices: SourceRef[];
  onSelect: (item: SourceRef) => void;
  onRetry: () => void;
}) {
  const { t } = useI18n();
  const file = sources && Object.hasOwn(sources.files, reference.path) ? sources.files[reference.path] : undefined;
  const excerpt = file && sourceExcerpt(file.content, reference);
  const listed = choices.some((item) => item.path === reference.path && item.function === reference.function)
    ? choices : [...choices, reference];
  return (
    <section aria-label={t("Source files")} className="source-panel">
      <div className="source-options">
        {listed.map((item) => (
          <button key={`${item.path}:${item.function}`} type="button"
            aria-pressed={item.path === reference.path && item.function === reference.function}
            onClick={() => onSelect(item)}>{item.path.split("/").at(-1)} <code>{item.function}</code></button>
        ))}
      </div>
      {error && <p>{t(error)} <button type="button" onClick={onRetry}>{t("Reload source")}</button></p>}
      {!error && !sources && <p>{t("Loading Python source…")}</p>}
      {sources && !file && <p>{t("This source file is unavailable in the release.")}</p>}
      {sources && excerpt && (
        <>
          <div className="source-meta">
            <code>{reference.path}:{excerpt.line}</code>
            <span>{t("Release")} <code title={sources.releaseId}>{sources.releaseId.length > 16 ? sources.releaseId.slice(0, 12) : sources.releaseId}</code></span>
          </div>
          <pre tabIndex={0} aria-label={t("Python source")}><code>
            {excerpt.declaration && <><mark>{excerpt.declaration}</mark>{"\n"}</>}{excerpt.body}
          </code></pre>
          <details className="full-source">
            <summary>{t("Read full file")}</summary>
            <pre tabIndex={0} aria-label={t("Full Python source")}><code>{file?.content}</code></pre>
          </details>
        </>
      )}
    </section>
  );
}
