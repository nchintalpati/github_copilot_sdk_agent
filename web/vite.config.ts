import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Keep the dev proxy in sync with the backend: read WEB_PORT from the repo-root
// .env (one parent up from web/). Set WEB_PORT in .env if port 8000 is taken.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, `${process.cwd()}/..`, "");
  const backendPort = env.WEB_PORT || "8000";
  return {
    plugins: [react()],
    server: {
      proxy: { "/chat": `http://127.0.0.1:${backendPort}` },
    },
    test: {
      globals: true,
      environment: "jsdom",
      setupFiles: ["./src/setupTests.ts"],
    },
  };
});
