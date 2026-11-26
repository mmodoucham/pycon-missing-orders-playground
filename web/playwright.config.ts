import { defineConfig } from "@playwright/test";

const port = 4173;
const browsers = ["chromium", "firefox", "webkit"] as const;
const configured = process.env.LAB_TEST_BROWSERS?.split(",") ?? ["chromium"];

export default defineConfig({
  testDir: "./tests",
  projects: browsers.filter((name) => configured.includes(name)).map((browserName) => ({
    name: browserName, use: { browserName },
  })),
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    serviceWorkers: "block",
    // The animated stage replays traces beat by beat; reduced motion shows results immediately.
    reducedMotion: "reduce",
    // Tests start as returning visitors; tests/onboarding.spec.ts covers the first-visit guide.
    storageState: {
      cookies: [],
      origins: [{ origin: `http://127.0.0.1:${port}`, localStorage: [{ name: "missing-orders-lab:onboarded:v1", value: "1" }] }],
    },
  },
  webServer: {
    command: `LAB_BASE_PATH=/workshop/lab/ npm run build && LAB_BASE_PATH=/workshop/lab/ npm run preview -- --host 127.0.0.1 --port ${port} --strictPort`,
    port,
  },
});
