import { defineConfig } from "@playwright/test";

const baseURL = process.env.BASE_URL ?? "http://localhost:5173";

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL,
  },
  webServer: process.env.BASE_URL
    ? undefined
    : [
        {
          command: ".venv\\Scripts\\python.exe scripts/run_test_server.py",
          cwd: "../backend",
          url: "http://127.0.0.1:8000/health",
          reuseExistingServer: !process.env.CI,
        },
        {
          command: "npm run dev -- --host localhost --port 5173",
          url: "http://localhost:5173",
          reuseExistingServer: !process.env.CI,
        },
      ],
});
