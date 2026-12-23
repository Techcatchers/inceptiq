import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import type { ReactNode } from "react";
import { AuthGate } from "@/features/auth/components/AuthGate";
import { QueryProvider } from "@/lib/query";
import { UiProviders } from "@/ui/providers";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: "INCEPTIQ",
  description: "Business logic conformance and simulation.",
};

// The browser's own chrome on the warm paper page: `theme-color` must match the page background, and
// a meta tag can't read a CSS variable, so this is the one place a token value is written twice.
// `web/ui/tokens.test.ts` holds the two in step.
export const viewport: Viewport = { themeColor: "#F5F3EF" };

// Light only (PRD 12 §2). UiProviders wires HeroUI links into the router; AuthGate is inside it so
// the sign-in screens can use ui/ components. Every API read goes through TanStack Query (12 §5).
export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en" className={`${geist.variable} ${geistMono.variable}`} data-theme="light">
      <body>
        <QueryProvider>
          <UiProviders>
            <AuthGate>{children}</AuthGate>
          </UiProviders>
        </QueryProvider>
      </body>
    </html>
  );
}
