import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Every page in CivicConnect is per-user and role-gated, so we use the
  // standard dynamic rendering model rather than Cache Components.
  cacheComponents: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  experimental: {
    serverActions: {
      // Complaint photos / evidence are uploaded through Server Actions.
      bodySizeLimit: "12mb",
    },
  },
  serverExternalPackages: ["@prisma/client", "bcryptjs"],
};

export default nextConfig;
