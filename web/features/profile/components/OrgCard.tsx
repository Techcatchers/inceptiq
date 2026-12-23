"use client";

// The organisation: its name and logo, shared by every project. It saves itself:
// a secondary Save in its footer, and when it saved. An org that doesn't
// exist yet is created by this Save. A failed save keeps what was typed.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { CircleX } from "@/ui/icons";
import { FieldError, Input, Label, TextField } from "@/ui/text-field";
import type { Org } from "../api";
import { slugify } from "../helpers";
import { useSaveOrg, useUnsavedWarning } from "../hooks";
import { LogoField } from "./LogoField";

interface Props {
  org: Org | null;
  /** The stored logo's URL, or null. */
  storedLogo: string | null;
}

export function OrgCard({ org, storedLogo }: Props) {
  const [name, setName] = useState(org?.name ?? "");
  const [logo, setLogo] = useState<File | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  // What was last saved: the org's name, then whatever this card saved.
  const [base, setBase] = useState(org?.name ?? "");
  const save = useSaveOrg();
  const dirty = name !== base || logo !== null;
  useUnsavedWarning(dirty);

  const submit = () => {
    const trimmed = name.trim();
    if (!trimmed) {
      setNameError("Enter your organisation's name.");
      return;
    }
    setNameError(null);
    // Note: one org per deployment (ADR 0002 §2), so its slug is derived once and then kept.
    const slug = org?.slug ?? (slugify(trimmed) || "org");
    save.mutate(
      { slug, name: trimmed, logo },
      {
        onSuccess: () => {
          setBase(trimmed);
          setName(trimmed);
          setLogo(null);
          setSavedAt(new Date().toISOString());
        },
      },
    );
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Organisation</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">Shared by every project</span>
      </CardHeader>
      <CardBody className="tablet:grid-cols-2 gap-6">
        <TextField
          value={name}
          onChange={setName}
          isInvalid={Boolean(nameError)}
          isRequired
          autoComplete="organization"
          name="org"
        >
          <Label>
            Name<span className="sr-only"> of the organisation</span>
          </Label>
          <Input
            onKeyDown={(event) => {
              if (event.key === "Enter") submit();
            }}
          />
          <FieldError>{nameError}</FieldError>
        </TextField>
        <LogoField orgName={name} file={logo} storedLogo={storedLogo} onPick={setLogo} />
      </CardBody>
      <CardFooter className="justify-end">
        {save.error && (
          <p role="alert" className="text-meta text-danger mr-auto flex items-start gap-1.5">
            <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
            The organisation wasn&apos;t saved: {messageOf(save.error)} Everything you entered is
            still here.
          </p>
        )}
        <span role="status" className="text-meta text-ink-muted tabular-nums">
          {savedAt && !dirty && `Saved ${formatClock(savedAt)}`}
        </span>
        <Button variant="secondary" isPending={save.isPending} onPress={submit}>
          {save.isPending ? "Saving…" : "Save"}
        </Button>
      </CardFooter>
    </Card>
  );
}
