import { useEffect, useId, useRef, type ReactNode } from "react";
import { useI18n } from "../i18n";

export interface CodeDocument { path: string; lines: ReactNode[] }

/** A snapshot of the selected file stays readable while the simulation continues. */
export function CodeViewer({ document, onClose, restoreFocus }: { document: CodeDocument; onClose: () => void; restoreFocus: HTMLElement | null }) {
  const { t } = useI18n();
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current;
    const previous = restoreFocus ?? window.document.activeElement;
    element?.showModal();
    return () => {
      if (element?.open) element.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, [restoreFocus]);

  return (
    <dialog ref={dialog} className="code-dialog" aria-labelledby={titleId} onClose={onClose}>
      <header>
        <div><h2 id={titleId}>{t("Python source code")}</h2><p className="code-dialog-path">{document.path}</p></div>
        <button type="button" onClick={() => dialog.current?.close()}>{t("Close expanded code")}</button>
      </header>
      <pre tabIndex={0} aria-label={t("Full Python file")}><code>
        {document.lines.map((line, index) => <span key={index} className="code-viewer-line">{line}{"\n"}</span>)}
      </code></pre>
    </dialog>
  );
}
