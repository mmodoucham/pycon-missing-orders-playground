/** Only this lab's preferences are cleared; cached runtime assets remain available offline. */
const preferenceKeys = [
  "missing-orders-lab-settings-v1",
  "missing-orders-lab:onboarded:v1",
  "missing-orders-lab:language:v1",
] as const;

export function startFresh(): void {
  for (const key of preferenceKeys) {
    try { window.localStorage.removeItem(key); }
    catch { /* The session can still restart when browser storage is blocked. */ }
  }
  // A new document also discards active workers, predictions, traces and playback timers.
  window.location.assign(import.meta.env.BASE_URL);
}
