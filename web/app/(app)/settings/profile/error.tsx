"use client";

import { RouteError } from "@/features/app-frame/components/RouteError";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  return <RouteError error={error} retry={retry} where="settings/profile" />;
}
