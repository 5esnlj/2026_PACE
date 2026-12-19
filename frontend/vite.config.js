import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // VS Code 포트 포워딩(*.devtunnels.ms)으로 열어도 동작하도록 외부 호스트를 허용하고 /api를 백엔드로 넘긴다.
  server: {
    port: 5173,
    strictPort: true,
    allowedHosts: [".devtunnels.ms"],
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  preview: { allowedHosts: [".devtunnels.ms"], proxy: { "/api": "http://127.0.0.1:8000" } },
});
