import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// The built bundle is committed to orcpixels/static so a source checkout and the
// PyInstaller installer need no Node. `npm run build` here regenerates it.
export default defineConfig({
  plugins: [preact()],
  base: "/",
  build: { outDir: "../orcpixels/static", emptyOutDir: true, assetsDir: "assets" },
  server: { proxy: { "/api": "http://127.0.0.1:8765", "/logo.png": "http://127.0.0.1:8765" } },
});
