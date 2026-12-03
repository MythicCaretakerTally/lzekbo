// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const GATEWAY = process.env.REMY_GATEWAY || "http://127.0.0.1:18792";

export default defineConfig({
  plugins: [react()],
  base: "/control/",
  build: { outDir: "../../src/remy/webui/control", emptyOutDir: true },
  server: {
    port: 5274,
    proxy: {
      "/api": { target: GATEWAY, changeOrigin: true },
      "/ws": { target: GATEWAY, ws: true },
    },
  },
});
