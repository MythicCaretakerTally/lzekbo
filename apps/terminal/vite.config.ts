import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const GATEWAY = process.env.REMY_GATEWAY || "http://127.0.0.1:18792";

export default defineConfig({
  plugins: [react()],
  base: "/trade/",
  build: { outDir: "../../src/remy/webui/terminal", emptyOutDir: true },
  server: {
    port: 5273,
    proxy: {
      "/api": { target: GATEWAY, changeOrigin: true },
      "/ws": { target: GATEWAY, ws: true },
    },
  },
});
