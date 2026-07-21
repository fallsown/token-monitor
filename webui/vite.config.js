import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = fileURLToPath(new URL(".", import.meta.url));
const outputDir = resolve(projectRoot, "../token_monitor/ui-vue");

function wkWebViewIndex() {
  return {
    name: "wkwebview-classic-index",
    closeBundle() {
      mkdirSync(outputDir, { recursive: true });
      writeFileSync(
        resolve(outputDir, "index.html"),
        `<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="color-scheme" content="light" />
    <title>Token Monitor 工作台</title>
    <link rel="stylesheet" href="./assets/style.css" />
  </head>
  <body>
    <div id="app"></div>
    <script defer src="./assets/app.js"></script>
  </body>
</html>
`,
        "utf8",
      );
    },
  };
}

export default defineConfig({
  base: "./",
  define: {
    "process.env.NODE_ENV": JSON.stringify("production"),
  },
  plugins: [vue(), wkWebViewIndex()],
  build: {
    outDir: outputDir,
    emptyOutDir: true,
    assetsDir: "assets",
    lib: {
      entry: resolve(projectRoot, "src/main.js"),
      name: "TokenMonitorWebUI",
      formats: ["iife"],
      fileName: () => "assets/app.js",
      cssFileName: "assets/style",
    },
  },
});
