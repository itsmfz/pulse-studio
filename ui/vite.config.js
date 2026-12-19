import {fileURLToPath, URL} from "node:url"
import {defineConfig} from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"

export default defineConfig({
  base: "./",
  plugins: [react(),tailwindcss()],
  resolve: {alias: {"@": fileURLToPath(new URL("./src",import.meta.url))}},
  build: {target:"chrome120",outDir:"host/dist",emptyOutDir:true,assetsInlineLimit:0},
})
