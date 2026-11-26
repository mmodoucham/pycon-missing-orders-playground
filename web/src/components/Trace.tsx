import { useI18n } from "../i18n";
import type { TraceEvent } from "../runtime/model";

export function Trace({ events, inspect }: { events: TraceEvent[]; inspect: (event: TraceEvent) => void }) {
  const { t } = useI18n();
  if (!events.length) return <p className="trace-empty">{t("Run the experiment or step once to record the first transition.")}</p>;
  return (
    <ol className="trace-list" tabIndex={0} aria-label={t("Trace events")}>
      {events.map((event) => {
        const kind = t(event.kind.replaceAll("_", " "));
        return (
          <li key={event.sequence}>
            <span className="event-number">{event.sequence.toString().padStart(2, "0")}</span>
            <div>
              <div className="event-heading"><strong>{kind}</strong><span>{t("Tick {tick}", { tick: event.tick })} · {t(event.component)}</span></div>
              <p>{t(event.explanation)}</p>
              {(event.shop_id || event.order_id || event.date || event.job_id) && (
                <p className="event-context">{[
                  event.shop_id && t("Shop {id}", { id: event.shop_id }),
                  event.order_id && t("Order {id}", { id: event.order_id }),
                  event.date, event.job_id,
                ].filter(Boolean).join(" · ")}</p>
              )}
              {eventDetails(event, t)}
              <button type="button" className="text-button" aria-label={t("Inspect source for {kind}", { kind })} onClick={() => inspect(event)}>
                {t("Inspect source")}
              </button>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function eventDetails(event: TraceEvent, t: ReturnType<typeof useI18n>["t"]) {
  const entries = Object.entries(event.details);
  if (!entries.length) return null;
  return (
    <dl className="event-details">
      {entries.map(([key, value]) => (
        <div key={key}><dt>{t(key.replaceAll("_", " "))}</dt><dd>{typeof value === "boolean" ? t(value ? "Yes" : "No") : value}</dd></div>
      ))}
    </dl>
  );
}
