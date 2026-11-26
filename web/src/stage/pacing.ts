import type { TraceEvent } from "../runtime/model";

const readingMoments = new Set([
  "allocation_failed", "worker_restarted", "lease_expired", "partial_report",
  "report_reconciled", "scheduled_import_verified", "rollback_waiting",
]);

/** Teach each transition slowly once; repeated batch mechanics can then move faster. */
export function readingBeats(trace: TraceEvent[]): number[] {
  const seen = new Set<string>();
  return trace.map((event) => {
    const repeated = seen.has(event.kind);
    seen.add(event.kind);
    if (readingMoments.has(event.kind) || (event.kind === "permit_acquired" && Number(event.details.delivery) > 1)) return 2_200;
    // A repeated identified order is the retry lesson, not repetitive batch machinery.
    if (event.order_id !== null) return 1_500;
    return repeated ? 350 : 1_500;
  });
}
