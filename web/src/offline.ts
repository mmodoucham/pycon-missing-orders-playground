export type OfflineState = "preparing" | "ready" | "unavailable";

function check(worker: ServiceWorker, repair: boolean): Promise<boolean> {
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const finish = (ready: boolean) => {
      window.clearTimeout(timeout);
      channel.port1.close();
      resolve(ready);
    };
    const timeout = window.setTimeout(() => finish(false), 20_000);
    channel.port1.onmessage = (event: MessageEvent<boolean>) => finish(event.data === true);
    try {
      worker.postMessage({ kind: "offline-status", releaseId: __LAB_RELEASE_ID__, repair }, [channel.port2]);
    } catch {
      channel.port2.close();
      finish(false);
    }
  });
}

export function watchOffline(onState: (state: OfflineState) => void, retry: boolean): () => void {
  if (import.meta.env.DEV || !("serviceWorker" in navigator)) {
    onState("unavailable");
    return () => {};
  }

  const workers = navigator.serviceWorker;
  const base = new URL(import.meta.env.BASE_URL, window.location.origin);
  const cleanup: (() => void)[] = [];
  let stopped = false;
  let checking = false;
  let pending: boolean | undefined;
  let registration: ServiceWorkerRegistration | undefined;
  let installation: ServiceWorker | null = null;

  function update(state: OfflineState): void {
    if (!stopped) onState(state);
  }

  async function refresh(repair = false): Promise<void> {
    if (stopped) return;
    if (checking) {
      pending = repair || pending || false;
      return;
    }
    const controlling = workers.controller;
    if (!controlling) {
      if (installation?.state === "redundant") update("unavailable");
      return;
    }
    checking = true;
    try {
      const ready = await check(controlling, repair && navigator.onLine);
      if (controlling === workers.controller) update(ready ? "ready" : "unavailable");
    } finally {
      checking = false;
      if (pending !== undefined) {
        const repairPending = pending;
        pending = undefined;
        void refresh(repairPending);
      }
    }
  }

  function observeInstallation(): void {
    installation = registration?.installing ?? null;
    if (!installation) return;
    const worker = installation;
    const onStateChange = () => { void refresh(); };
    worker.addEventListener("statechange", onStateChange);
    cleanup.push(() => worker.removeEventListener("statechange", onStateChange));
  }

  function onVisibility(): void {
    if (document.visibilityState === "visible") void refresh();
  }

  const onNetworkChange = () => { void refresh(navigator.onLine); };
  const onControllerChange = () => { void refresh(); };
  workers.addEventListener("controllerchange", onControllerChange);
  document.addEventListener("visibilitychange", onVisibility);
  window.addEventListener("online", onNetworkChange);
  window.addEventListener("offline", onNetworkChange);
  window.addEventListener("focus", onVisibility);
  const timer = window.setInterval(onVisibility, 10_000);
  update("preparing");
  if (workers.controller) void refresh(retry);
  void workers.register(new URL("sw.js", base), { scope: base.href, updateViaCache: "none" }).then((result) => {
    if (stopped) return;
    registration = result;
    result.addEventListener("updatefound", observeInstallation);
    cleanup.push(() => result.removeEventListener("updatefound", observeInstallation));
    observeInstallation();
    if (!workers.controller && !result.installing && !result.waiting && !result.active) update("unavailable");
  }).catch(() => {
    if (!workers.controller) update("unavailable");
  });

  return () => {
    stopped = true;
    window.clearInterval(timer);
    workers.removeEventListener("controllerchange", onControllerChange);
    document.removeEventListener("visibilitychange", onVisibility);
    window.removeEventListener("online", onNetworkChange);
    window.removeEventListener("offline", onNetworkChange);
    window.removeEventListener("focus", onVisibility);
    for (const dispose of cleanup) dispose();
  };
}
