import { useI18n } from "../i18n";
import type { ChapterId } from "../chapters/catalog";
import type { Snapshot, TraceEvent } from "../runtime/model";

const openingDates = ["2026-11-01", "2026-11-02", "2026-11-03"];

export function Report({ chapter, snapshot, trace }: { chapter: ChapterId; snapshot?: Snapshot; trace: TraceEvent[] }) {
  const { t, locale } = useI18n();
  const dateFormat = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-US", { month: "short", day: "2-digit", timeZone: "UTC" });
  const dateLabel = (day: string) => dateFormat.format(new Date(`${day}T00:00:00Z`));
  const checked = snapshot?.coverage.checked ?? [];
  const emptyDays = trace.filter((event) => event.kind === "empty_day_checked" && event.date && event.details.complete === true);
  const dates = snapshot?.coverage.expected ?? (
    chapter === "report" || chapter === "coverage" || chapter === "recovery" ? openingDates : []
  );
  const partial = trace.find((event) => event.kind === "partial_report");
  return (
    <section className="report" aria-labelledby="report-heading">
      <div className="report-header">
        <div>
          <p className="report-subtitle">{t("Shop sales")}</p>
          <h2 id="report-heading">{t("Daily sales report")}</h2>
        </div>
        <span className={`coverage-indicator ${snapshot?.coverage.complete ? "verified" : ""}`} aria-label={t("Date coverage")}>
          {snapshot ? t("{checked} / {total} dates checked", { checked: checked.length, total: dates.length }) : t("Awaiting import")}
        </span>
      </div>
      {dates.length > 0 ? (
        <div className="report-table" tabIndex={dates.length > 7 ? 0 : undefined} role={dates.length > 7 ? "region" : undefined}
          aria-label={dates.length > 7 ? t("Report dates") : undefined}>
          <table>
            <thead><tr><th scope="col">{t("Date")}</th><th scope="col">{t("Sales units")}</th><th scope="col">{t("Source coverage")}</th></tr></thead>
            <tbody>
              {dates.map((day) => {
                const complete = checked.includes(day);
                const recorded = snapshot?.report.totals[day];
                return (
                  <tr key={day} className={snapshot && !complete ? "unchecked" : undefined}>
                    <th scope="row"><time dateTime={day}>{dateLabel(day)}</time></th>
                    <td>{recorded ?? (complete ? 0 : "—")}</td>
                    <td><span className={complete ? "verified-text" : undefined}>
                      {t(snapshot ? complete ? "Checked" : "Unchecked" : "Awaiting trace")}
                    </span></td>
                  </tr>
                );
              })}
              {emptyDays.map((event) => (
                <tr key={event.sequence}>
                  <th scope="row"><time dateTime={event.date ?? undefined}>{dateLabel(event.date ?? "")}</time></th>
                  <td>0</td><td><span className="verified-text">{t("Checked, empty")}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="report-empty">{t("Start the experiment to see what the import writes to the report.")}</p>}
      {snapshot && (
        <div className="report-total">
          <div><span>{t("Total sales")}</span> <strong aria-label={t("Report total")}>{snapshot.report.total}</strong></div>
          <div><strong aria-label={t("Logical orders")}>{snapshot.report.order_count}</strong> {t(snapshot.report.order_count === 1 ? "logical order" : "logical orders")}</div>
        </div>
      )}
      {chapter === "memory" && (
        <div className="report-memory">
          <h3>{t("Modeled memory")}</h3>
          <dl>
            <div><dt>{t("Budget")}</dt><dd>{t("{count} units", { count: snapshot?.config.memory_budget ?? 100 })}</dd></div>
            {snapshot && <div><dt>{t("Peak")}</dt><dd><span aria-label={t("Peak modeled memory")}>{snapshot.resources.memory_peak}</span> {t("units")}</dd></div>}
          </dl>
        </div>
      )}
      {chapter === "coverage" && partial && snapshot?.coverage.complete && (
        <p className="report-note">{t("Before repair, {checked} of {dates} dates were checked and the report totaled {total} units.", { checked: String(partial.details.checked_days), dates: dates.length, total: String(partial.details.total) })}</p>
      )}
    </section>
  );
}
