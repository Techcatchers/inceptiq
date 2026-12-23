"use client";

import { createContext, useContext } from "react";
import type { Identity } from "@/lib/auth/status";

// Who is signed in, for the avatar menu and routing. `null` when auth is disabled.
export const IdentityContext = createContext<Identity | null>(null);

/** @public */
export function useIdentity(): Identity | null {
  return useContext(IdentityContext);
}
