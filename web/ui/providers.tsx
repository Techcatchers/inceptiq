"use client";

// Client-side navigation for HeroUI links and buttons with href (React Aria's RouterProvider).
// No theme provider: the app is light only.
import { RouterProvider } from "@heroui/react";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

export function UiProviders({ children }: { children: ReactNode }) {
  const router = useRouter();
  return (
    <RouterProvider
      navigate={(href) => {
        router.push(href);
      }}
    >
      {children}
    </RouterProvider>
  );
}
