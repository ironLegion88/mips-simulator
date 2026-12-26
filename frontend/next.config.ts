import { existsSync, readFileSync } from "fs";
import type { NextConfig } from "next";

// Where scripts/copy-engine.mjs put the simulator that runs in the browser
const manifest = "public/engine/manifest.json";

const nextConfig: NextConfig = {
  output: "export", // plain files in out/, for any static host
  devIndicators: false,
  env: {
    // Always set, so that a build contains only the engine it uses
    NEXT_PUBLIC_ENGINE: process.env.NEXT_PUBLIC_ENGINE ?? "browser",
    NEXT_PUBLIC_ENGINE_FILES: existsSync(manifest) ? JSON.stringify(JSON.parse(readFileSync(manifest, "utf8"))) : "",
  },
};

export default nextConfig;
