import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

/** IQ_DEV_ORIGINS: comma-separated hostnames, e.g. "iq.example.dev,demo.example.dev". */
function devOrigins(value: string | undefined): string[] {
  return (value ?? "")
    .split(",")
    .map((host) => host.trim())
    .filter(Boolean);
}

// Static export (PRD 06 §4, 12 §5): `next build` writes out/, served from Cloud Storage behind Cloud CDN.
export default function config(phase: string): NextConfig {
  return {
    output: "export",
    trailingSlash: true, // about/index.html, which the bucket serves for /about/
    images: { unoptimized: true },
    reactStrictMode: true,
    poweredByHeader: false,
    // The load balancer routes /api/* to the API; locally `next dev` proxies it, so vendor-auth cookies flow (06 §5).
    ...(phase === PHASE_DEVELOPMENT_SERVER && {
      // Local only: Next blocks its dev resources (chunks, HMR) for any origin but localhost. Open
      // them to the quick-tunnel domains only, plus the hostnames in IQ_DEV_ORIGINS for a named
      // tunnel, so every other site you visit keeps Next's cross-origin protection. Never applies
      // to the static export.
      allowedDevOrigins: [
        "*.trycloudflare.com",
        "*.ngrok-free.app",
        "*.ngrok.app",
        ...devOrigins(process.env.IQ_DEV_ORIGINS),
      ],
      // IQ_SHOTS=1 for screenshots: no Next badge over the page's corner (PRD 12 §13, Looked at).
      ...(process.env.IQ_SHOTS === "1" && { devIndicators: false as const }),
      skipTrailingSlashRedirect: true, // /api/* must reach FastAPI unchanged
      rewrites: async () => [
        {
          source: "/api/:path*",
          destination: `${process.env.API_BASE_URL ?? "http://localhost:8000"}/api/:path*`,
        },
      ],
    }),
  };
}
