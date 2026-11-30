import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  server: { fs: { allow: [".", "../docs/assets/rebuttalflow-architecture.png"] } },
  build: { license: { fileName: "third-party-licenses.txt" } },
});
