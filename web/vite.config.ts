import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In development Vite proxies /api so the session cookie stays same-origin.
// Vercel applies the same-origin API proxy in vercel.mjs.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { "/api": "http://localhost:8000" } },
  build: { sourcemap: false },
});
