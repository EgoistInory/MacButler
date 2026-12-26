import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";

const project = fileURLToPath(new URL("..", import.meta.url));
const evidence =
  process.env.MACBUTLER_QA_DIR || "/private/tmp/macbutler-acceptance";

export default defineConfig({
  testDir: "./e2e",
  timeout: 90000,
  expect: { timeout: 10000 },
  workers: 1,
  retries: 0,
  outputDir: `${evidence}/test-results`,
  reporter: [["list"], ["json", { outputFile: `${evidence}/results.json` }]],
  use: { channel: "chrome", headless: true, trace: "retain-on-failure" },
  webServer: [8877, 8878, 8879].map((port) => ({
    command: `.venv/bin/python scripts/sandbox_server.py ${port === 8879 ? "" : "--with-brew"} --port ${port}`,
    cwd: project,
    url: `http://127.0.0.1:${port}/api/session`,
    reuseExistingServer: false,
    gracefulShutdown: { signal: "SIGINT" as const, timeout: 5000 },
    timeout: 15000,
  })),
  projects: [
    {
      name: "desktop",
      testMatch: [
        "maintenance.spec.ts",
        "deep-clean.spec.ts",
        "space-and-maintenance.spec.ts",
      ],
      use: {
        baseURL: "http://127.0.0.1:8877",
        viewport: { width: 1536, height: 1024 },
      },
    },
    {
      name: "mobile",
      testMatch: [
        "maintenance.spec.ts",
        "deep-clean.spec.ts",
        "space-and-maintenance.spec.ts",
      ],
      use: {
        baseURL: "http://127.0.0.1:8878",
        viewport: { width: 390, height: 844 },
      },
    },
    {
      name: "without-brew",
      testMatch: "brew-unavailable.spec.ts",
      use: {
        baseURL: "http://127.0.0.1:8879",
        viewport: { width: 1280, height: 800 },
      },
    },
  ],
});
