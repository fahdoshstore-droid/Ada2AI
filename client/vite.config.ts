import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
import { defineConfig, loadEnv } from "vite";

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  // YOLO Vision API base URL.
  // Dev default: local FastAPI (backend/main.py runs on :5001).
  // Prod: set VITE_YOLO_API_URL to the deployed YOLO backend origin.
  const yoloTarget = env.VITE_YOLO_API_URL || "http://localhost:5001";

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "src"),
      },
    },
    root: ".",
    publicDir: "public",
    build: {
      outDir: "dist",
      emptyOutDir: true,
    },
    server: {
      proxy: {
        // Proxy /yolo/* to the Python YOLO FastAPI backend during development.
        // In production this is handled by vercel.json rewrites (see VITE_YOLO_API_URL).
        "/yolo": {
          target: yoloTarget,
          changeOrigin: true,
          rewrite: (p) => p.replace(/^\/yolo/, ""),
        },
      },
    },
  };
});
