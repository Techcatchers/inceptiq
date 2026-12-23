"use client";

// /requests/ (a static export reads the CR from the query string, PRD 12 §5): `?cr=CR-1042&tab=…` is
// one request on its tab; with no `cr`, the project's requests.
import { useSearchParams } from "next/navigation";
import { CrView } from "./CrView";
import { RequestsIndex } from "./RequestsIndex";

export function CrPage() {
  const params = useSearchParams();
  const id = params.get("cr");
  return id ? <CrView key={id} id={id} /> : <RequestsIndex />;
}
