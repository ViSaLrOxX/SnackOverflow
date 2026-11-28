import { build } from "esbuild";

await build({
  entryPoints: ["web/main.ts"],
  bundle: true,
  format: "iife",
  target: "es2020",
  outfile: "dist/app.js",
});
console.log("built dist/app.js");
