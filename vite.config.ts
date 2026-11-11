import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    // Three.js is lazy-loaded and measures ~158 kB gzipped; allow its isolated vendor chunk.
    chunkSizeWarningLimit: 650,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return;
          if (id.includes("/node_modules/three/")) return "three";
          if (id.includes("/node_modules/react/") || id.includes("/node_modules/react-dom/")) return "react";
          if (id.includes("/node_modules/lucide-react/")) return "icons";
        },
      },
    },
  },
});
