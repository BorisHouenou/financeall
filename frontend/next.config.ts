import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n.ts");

const nextConfig: NextConfig = {
  // Standalone output creates a self-contained server in .next/standalone/
  // which is used by the production Docker image (runner stage).
  output: "standalone",
  images: {
    domains: ["localhost", "api.financeall.bj"],
  },
  experimental: {
    serverActions: {
      allowedOrigins: ["localhost:3000"],
    },
  },
};

export default withNextIntl(nextConfig);
