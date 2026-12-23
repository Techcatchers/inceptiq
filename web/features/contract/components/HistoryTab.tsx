"use client";

// History: every version, newest first.
import { useContractView } from "../context";
import { VersionCard } from "./VersionCard";

export function HistoryTab() {
  const { contract } = useContractView();
  const versions = [...contract.history].sort((a, b) => b.version - a.version);
  return (
    <>
      {versions.map((v) => (
        <VersionCard key={v.version} v={v} />
      ))}
    </>
  );
}
