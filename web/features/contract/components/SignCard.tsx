"use client";

// Sign v1 for Finance (ADR 0014 §4): which departments the
// signature counts for (a choice when there are several), whether it counts for the signer
// personally, why an earlier contract brings a department in (ADR 0015 §5), which systems it covers,
// any scenario left out of what's signed, then Sign. Signing is
// held in the browser for 10 seconds ("Signing v1 in 10 s · Undo"), then sent pinned to this version
// and fingerprint; focus moves to the status, and Undo returns it to Sign. Only someone with
// `can_sign` sees this card.
import { useRef, useState } from "react";
import { crHref } from "@/features/requests/helpers";
import { Button, ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { useContractView } from "../context";
import { signsFor } from "../helpers";
import { AssumedParams } from "./AssumedParams";
import { FOCUS_CARD } from "./layout";
import { LeftOutNote } from "./LeftOutNote";
import { SignFor } from "./SignFor";
import { SignHeld } from "./SignHeld";
import { SignScope } from "./SignScope";
import { SignWhy } from "./SignWhy";

const SIGN_WHY = "sign-why";

export function SignCard() {
  const { id, contract, signing } = useContractView();
  const signButton = useRef<HTMLButtonElement>(null);
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const can = contract.can_sign ?? { departments: [], as_person: false };
  const chosen = signing.held ?? {
    departments: can.departments.filter((d) => !skipped.has(d.id)),
    as_person: can.as_person,
  };
  const empty = chosen.departments.length === 0 && !chosen.as_person;
  const v = `v${String(contract.version)}`;
  const short = contract.fingerprint.slice(0, 7);
  const held = signing.held !== null;
  return (
    <Card variant="focus">
      <CardHeader>
        <CardTitle id={FOCUS_CARD} tabIndex={-1}>
          {empty ? `Sign ${v}` : `Sign ${v} ${signsFor(chosen.departments, chosen.as_person)}`}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <SignFor
          can={can}
          skipped={skipped}
          isReadOnly={held}
          onToggle={(dept, on) => {
            setSkipped((now) => {
              const next = new Set(now);
              if (on) next.delete(dept);
              else next.add(dept);
              return next;
            });
          }}
        />
        <SignWhy departments={chosen.departments} />
        <SignScope />
        {contract.excluded.map((x) => (
          <LeftOutNote key={x.scenario} scenario={x.scenario} reason={x.reason} />
        ))}
        <AssumedParams />
      </CardBody>
      <CardFooter>
        {held ? (
          <SignHeld
            v={v}
            sending={signing.sending}
            onUndo={() => {
              signing.undo();
              requestAnimationFrame(() => signButton.current?.focus());
            }}
          />
        ) : (
          <>
            <span id={SIGN_WHY} className="text-meta text-ink-muted">
              {empty
                ? "Tick a department to sign for."
                : `Signing pins your name to ${short}. Any change makes v${String(contract.version + 1)} and resets every signature.`}
            </span>
            <div className="flex gap-2 max-sm:w-full max-sm:*:flex-1">
              <ButtonLink variant="secondary" href={crHref(id, "conversation")}>
                Ask for a change
              </ButtonLink>
              <Button
                ref={signButton}
                variant="primary"
                isDisabled={empty}
                aria-describedby={empty ? SIGN_WHY : undefined}
                onPress={() => {
                  signing.sign(chosen);
                }}
              >
                Sign {v}
              </Button>
            </div>
          </>
        )}
      </CardFooter>
    </Card>
  );
}
