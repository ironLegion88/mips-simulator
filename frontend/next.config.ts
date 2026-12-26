import { existsSync, readFileSync } from "fs";
import type { NextConfig } from "next";

// Where scripts/copy-engine.mjs put the simulator that runs in the browser
const manifest = "public/engine/manifest.json";

// For a site that is not at the root of its address, as in BASE_PATH=/opcodile for user.github.io/opcodile
const basePath = process.env.BASE_PATH ?? "";

const nextConfig: NextConfig = {
  basePath,
  trailingSlash: basePath !== "", // else links to Code ask for BASE_PATH.txt, which is outside the site, and reload the page
  output: "export", // plain files in out/, for any static host
  devIndicators: false,
  env: {
    // Always set, so that a build contains only the engine it uses
    NEXT_PUBLIC_ENGINE: process.env.NEXT_PUBLIC_ENGINE ?? "browser",
    NEXT_PUBLIC_BASE_PATH: basePath, // Next.js puts it before links and its own files; files of public/ need it from us
    NEXT_PUBLIC_ENGINE_FILES: existsSync(manifest) ? JSON.stringify(JSON.parse(readFileSync(manifest, "utf8"))) : "",
  },
};

export default nextConfig;
