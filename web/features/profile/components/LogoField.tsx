"use client";

// The org's logo: a preview (the new file, the stored logo, or the placeholder initial) and a file
// picker. The file is checked against the API's limits before it's kept; it uploads on save.
import { useEffect, useRef, useState } from "react";
import { Button } from "@/ui/button";
import { Upload } from "@/ui/icons";
import { OrgMark } from "@/ui/org-mark";
import { LOGO_TYPES, logoProblem } from "../helpers";

interface Props {
  orgName: string;
  file: File | null;
  storedLogo: string | null;
  onPick: (file: File) => void;
}

export function LogoField({ orgName, file, storedLogo, onPick }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // An object URL is a resource to release: it's made when a file is picked (never during render), kept
  // in state, and revoked when it's replaced or the field unmounts.
  const [preview, setPreview] = useState<{ file: File; url: string } | null>(null);
  const live = useRef<string | null>(null);
  useEffect(
    () => () => {
      if (live.current) URL.revokeObjectURL(live.current);
    },
    [],
  );
  function show(picked: File) {
    if (live.current) URL.revokeObjectURL(live.current);
    live.current = URL.createObjectURL(picked);
    setPreview({ file: picked, url: live.current });
  }
  const shown = (file && preview?.file === file ? preview.url : null) ?? storedLogo;

  return (
    <div className="grid content-start gap-1">
      <span id="logo-label" className="text-ink font-medium">
        Logo
      </span>
      <div className="flex items-center gap-3">
        <OrgMark name={orgName || "?"} src={shown} size="lg" />
        <span className="grid min-w-0 flex-1 gap-0.5">
          <span className="truncate">
            {file?.name ?? (storedLogo ? "Current logo" : "No logo yet")}
          </span>
          <span className="text-meta text-ink-muted" id="logo-help">
            Square PNG, JPEG or WebP, up to 256&nbsp;KB. Shown in the top bar.
          </span>
        </span>
        <Button
          variant="secondary"
          aria-describedby="logo-label logo-help"
          onPress={() => input.current?.click()}
        >
          <Upload aria-hidden="true" />
          {shown ? "Replace" : "Upload"}
        </Button>
        <input
          ref={input}
          type="file"
          accept={LOGO_TYPES.join(",")}
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => {
            const picked = event.target.files?.[0];
            event.target.value = "";
            if (!picked) return;
            const found = logoProblem(picked);
            setProblem(found);
            if (found) return;
            show(picked);
            onPick(picked);
          }}
        />
      </div>
      {problem && (
        <p role="alert" className="text-meta text-danger">
          {problem}
        </p>
      )}
    </div>
  );
}
