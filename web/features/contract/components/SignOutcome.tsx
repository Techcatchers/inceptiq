"use client";

// What the last signature did, above Overview's cards: signed; the version moved while it was held
// (409: "v1 changed while you signed: here's v2"); refused (403: someone signed for that department
// first, or it isn't theirs to sign any more), in plain words; or another error, with the API's
// reason. A refusal takes focus, so a keyboard or screen-reader user lands on it.
import { useEffect, useRef } from "react";
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { useContractView } from "../context";
import { andList } from "@/features/requests/question-words";
import { signsFor } from "../helpers";

/** A 403 in plain words: what it was for, and what to do now. */
function refusedWords(as: { departments: { name: string }[]; as_person: boolean }): string {
  const names = as.departments.map((d) => d.name);
  const what = names.length
    ? `Someone else signed for ${andList(names)} first, or it isn't yours to sign any more.`
    : "It isn't yours to sign any more.";
  return `${what} The contract below is as it stands now.`;
}

export function SignOutcome() {
  const { contract, signing } = useContractView();
  const alert = useRef<HTMLDivElement>(null);
  const outcome = signing.outcome;
  useEffect(() => {
    if (outcome && outcome.kind !== "signed") alert.current?.focus();
  }, [outcome]);
  if (!outcome) return null;
  if (outcome.kind === "signed")
    return (
      <div role="status">
        <Banner
          tone="success"
          title={`Signed v${String(outcome.version)} ${signsFor(outcome.as.departments, outcome.as.as_person)}`}
        />
      </div>
    );
  const next =
    contract.version > (outcome.kind === "moved" ? outcome.version : Infinity)
      ? `here's v${String(contract.version)}`
      : "reading the new version…";
  return (
    <div ref={alert} tabIndex={-1} className="outline-none">
      {outcome.kind === "moved" ? (
        <Banner
          tone="warning"
          title={`v${String(outcome.version)} changed while you signed: ${next}`}
        >
          <p>Your signature wasn&apos;t saved. Read what changed in History, then sign again.</p>
        </Banner>
      ) : (
        <Banner tone="danger" title="Your signature wasn't saved">
          <p>{outcome.kind === "refused" ? refusedWords(outcome.as) : messageOf(outcome.error)}</p>
        </Banner>
      )}
    </div>
  );
}
