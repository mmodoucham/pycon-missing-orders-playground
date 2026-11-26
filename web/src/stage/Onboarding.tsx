import { useEffect, useRef, useState, type ReactNode } from "react";
import { LanguageSelect, useI18n, type Translator } from "../i18n";

const storageKey = "missing-orders-lab:onboarded:v1";

/** First-visit flag. Storage can be missing or blocked, so every access is guarded. */
export function hasOnboarded(): boolean {
  try {
    return window.localStorage.getItem(storageKey) === "1";
  } catch {
    return false;
  }
}

function markOnboarded(): void {
  try {
    window.localStorage.setItem(storageKey, "1");
  } catch {
    // Without storage the guide simply shows again next visit.
  }
}

/** A tiny version of the stage, so the legend points at shapes people will recognise. */
function MiniStage() {
  const { t } = useI18n();
  const node = (x: number, label: string, color: string, shape: ReactNode) => (
    <g transform={`translate(${x} 0)`}>
      {shape}
      <text x={0} y={78} fill={color}>{t(label)}</text>
    </g>
  );
  return (
    <svg className="onboard-mini" viewBox="-50 -20 640 110" aria-hidden="true">
      <defs>
        <marker id="onboard-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0 0L10 5L0 10z" fill="var(--m-dim)" />
        </marker>
      </defs>
      {[[40, 99], [175, 232], [308, 364], [440, 504]].map(([a, b]) => (
        <path key={a} d={`M${a} 25H${b}`} className="onboard-wire" markerEnd="url(#onboard-arrow)" />
      ))}
      {node(0, "Shop", "var(--m-blue)", <><rect x={-34} y={-12} width={68} height={74} rx={8} className="onboard-box" />
        {[8, 26, 44].map((y) => <circle key={y} cx={14} cy={y} r={6} fill="var(--m-blue)" />)}</>)}
      {node(137, "Worker", "var(--m-ink)", <><rect x={-34} y={-12} width={68} height={74} rx={8} className="onboard-box" />
        <circle cx={0} cy={25} r={14} fill="none" stroke="var(--m-ink)" strokeWidth={3} strokeDasharray="5 3" /></>)}
      {node(270, "Database", "var(--m-teal)", <><path d="M-34 -2V52A34 9 0 0 0 34 52V-2" fill="none" stroke="var(--m-teal)" strokeWidth={2} />
        <ellipse cx={0} cy={-2} rx={34} ry={9} fill="none" stroke="var(--m-teal)" strokeWidth={2} /></>)}
      {node(402, "Report", "var(--m-yellow)", <><rect x={-34} y={-12} width={68} height={74} rx={8} className="onboard-box" />
        {[[-18, 30], [0, 44], [18, 20]].map(([x, h]) => <rect key={x} x={x - 6} y={54 - h} width={12} height={h} fill="var(--m-yellow)" />)}</>)}
      {node(534, "You", "var(--m-green)", <><circle cx={0} cy={12} r={14} fill="none" stroke="var(--m-green)" strokeWidth={2} />
        <path d="M-24 56Q0 22 24 56" fill="none" stroke="var(--m-green)" strokeWidth={2} /></>)}
    </svg>
  );
}

function guideSteps(t: Translator): { title: string; body: ReactNode }[] { return [
  {
    title: t("Welcome to the Missing Orders Lab"),
    body: <>
      <p className="onboard-lead">{t("An online shop sells things all day. Every night, a program copies the day’s orders into a database. Every morning, someone reads a sales report.")}</p>
      <p>{t("In this lab, ")}<b>{t("that report is wrong")}</b>{t(", and nothing crashed to warn anyone. Each of the six chapters shows one reason why, and how to fix it.")}</p>
    </>,
  },
  {
    title: t("What you’re looking at"),
    body: <>
      <MiniStage />
      <dl className="onboard-legend">
        <div><dt style={{ color: "var(--m-blue)" }}>{t("Shop")}</dt><dd>{t("Where the orders really are. One dot per day.")}</dd></div>
        <div><dt>{t("Queue & worker")}</dt><dd>{t("A to-do list of import jobs, and the program that does them.")}</dd></div>
        <div><dt style={{ color: "var(--m-teal)" }}>{t("Database")}</dt><dd>{t("Where saved orders end up. Each saved order is a little tag.")}</dd></div>
        <div><dt style={{ color: "var(--m-yellow)" }}>{t("Report")}</dt><dd>{t("The total and a bar per day. This is what people trust.")}</dd></div>
      </dl>
      <p className="onboard-note">{t("Moving dots are orders travelling. The line under the picture says what’s happening right now.")}</p>
    </>,
  },
  {
    title: t("How each chapter works"),
    body: <ol className="onboard-steps">
      <li><b>{t("Read the “Watch for” hint.")}</b>{t(" It tells you where to look.")}</li>
      <li><b>{t("Press Run experiment.")}</b>{t(" Or press Step to go one move at a time.")}</li>
      <li><b>{t("Watch the picture.")}</b>{t(" The caption narrates each step.")}</li>
      <li><b>{t("Read the Takeaway.")}</b>{t(" One sentence: the lesson of the chapter.")}</li>
      <li><b>{t("Try the buttons along the top.")}</b>{t(" Each one changes the setup, so you can see the problem and the fix.")}</li>
    </ol>,
  },
  {
    title: t("Nothing here is real, so go ahead and break it"),
    body: <>
      <p className="onboard-lead">{t("The shops, orders and servers are made up. The program, though, is real Python running inside your browser.")}</p>
      <ul className="onboard-keys">
        <li><kbd>{"←"}</kbd> <kbd>{"→"}</kbd>{t(" previous / next chapter")}</li>
        <li><kbd>{"F"}</kbd>{t(" full screen")}</li>
        <li><b>{t("Story")}</b>{", "}<b>{t("Trace")}</b>{t(" and ")}<b>{t("Source")}</b>{t(" (bottom right) show the details and the code")}</li>
        <li><b>{"?"}</b>{t(" (bottom right) opens this guide again")}</li>
      </ul>
    </>,
  },
]; }

export function Onboarding({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const steps = guideSteps(t);
  const [step, setStep] = useState(0);
  const dialog = useRef<HTMLDivElement>(null);
  const last = step === steps.length - 1;

  function close(): void {
    markOnboarded();
    onClose();
  }

  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog.current?.focus();
    return () => previous?.focus();
  }, []);

  useEffect(() => dialog.current?.querySelector<HTMLElement>(".onboard-next")?.focus(), [step]);

  return (
    <div className="onboard-backdrop" onClick={(event) => event.target === event.currentTarget && close()}>
      <div ref={dialog} className="onboard" role="dialog" aria-modal="true" aria-labelledby="onboard-title" tabIndex={-1}
        onKeyDown={(event) => {
          if (event.key === "Escape") { event.stopPropagation(); close(); }
          else if (event.key === "ArrowRight" && !(event.target instanceof HTMLSelectElement) && !last) setStep(step + 1);
          else if (event.key === "ArrowLeft" && !(event.target instanceof HTMLSelectElement) && step > 0) setStep(step - 1);
          else if (event.key === "Tab") {
            // Keep focus inside the guide while it is open.
            const items = Array.from(dialog.current?.querySelectorAll<HTMLElement>("button:not([disabled]), select:not([disabled])") ?? []);
            const first = items[0], end = items.at(-1);
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); end?.focus(); }
            else if (!event.shiftKey && document.activeElement === end) { event.preventDefault(); first?.focus(); }
          }
        }}>
        <button type="button" className="onboard-skip" onClick={close}>{t("Skip intro")}</button>
        <LanguageSelect />
        <p className="onboard-count">{t("{current} of {total}", { current: step + 1, total: steps.length })}</p>
        <h2 id="onboard-title" key={`h${step}`}>{steps[step].title}</h2>
        <div className="onboard-body" key={step}>{steps[step].body}</div>
        <div className="onboard-foot">
          <div className="onboard-dots" aria-hidden="true">
            {steps.map((item, index) => <i key={item.title} className={index === step ? "on" : undefined} />)}
          </div>
          <button type="button" onClick={() => setStep(step - 1)} disabled={step === 0}>{t("Back")}</button>
          <button type="button" className="primary onboard-next" onClick={() => last ? close() : setStep(step + 1)}>
            {t(last ? "Start the first chapter" : "Next")}
          </button>
        </div>
      </div>
    </div>
  );
}
