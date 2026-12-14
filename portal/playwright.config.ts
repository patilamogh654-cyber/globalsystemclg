import { defineConfig } from "@playwright/test";

const baseURL = process.env.BASE_URL ?? "http://localhost:5173";

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL,
  },
  webServer: process.env.BASE_URL
    ? undefined
    : {
        command: "npm run dev -- --host localhost --port 5173",
        url: "http://localhost:5173",
        reuseExistingServer: !process.env.CI,
      },
});
