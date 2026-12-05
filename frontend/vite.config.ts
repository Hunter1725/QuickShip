import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  return {
    plugins: [react()],
    server: {
      host: "0.0.0.0",
      proxy: {
        "/api": {
          target: env.ORDERING_PROXY_TARGET || "http://localhost:8000",
          changeOrigin: true,
        },
        "/payment-api": {
          target: env.PAYMENT_PROXY_TARGET || "http://localhost:8001",
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/payment-api/, ""),
        },
        "/workflow": {
          target: env.WORKFLOW_PROXY_TARGET || "http://localhost:8020",
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/workflow/, ""),
        },
      },
    },
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.{ts,tsx}"],
      setupFiles: ["./src/test/setup.ts"],
      css: true,
      restoreMocks: true,
    },
  };
});
