import path from "node:path";
import { defineConfig } from "vitest/config";

const here = import.meta.dirname;

export default defineConfig({
  root: path.resolve(here, ".."),
  resolve: { alias: { "/vendor/elevenlabs.js": path.resolve(here, "elevenlabs.js") } },
  server: { fs: { allow: [path.resolve(here, "..")] } },
  test: {
    dir: here,
    include: ["**/*.test.js"],
    environment: "jsdom",
    environmentOptions: { jsdom: { url: "http://app.test/" } },
    restoreMocks: true,
    unstubGlobals: true,
    coverage: {
      provider: "v8",
      include: ["whisperchain/static/*.js"],
      reportsDirectory: path.resolve(here, "coverage"),
      thresholds: { lines: 100, branches: 100, functions: 100, statements: 100 },
    },
  },
});
