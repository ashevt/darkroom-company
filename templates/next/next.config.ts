import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.DARKROOM_NEXT_SERVER === "1" ? undefined : "export",
  trailingSlash: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
