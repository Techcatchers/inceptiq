"use client";

// A token pasted beside the sign-in (ADR 0019 §11): the body and footer of the card it sits in, the
// sign-in step's or the connection page's. Two fields, where the token reads and the token itself;
// saving is the test, so the button reads "Testing" and the fields go read-only while it runs. A
// refusal keeps both fields and says why in the catalog's words, inline under the field it names or
// in a banner, and focus moves there. `fixed`: a new token for the stored account, shown as text.
import type { ReactNode } from "react";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { CardBody, CardFooter } from "@/ui/card";
import { KeyRound, Lock, Users } from "@/ui/icons";
import type { Connection } from "../api";
import type { TokenCopy } from "../catalog";
import { useTokenForm } from "../token-form-state";
import { TokenField } from "./TokenField";

interface Props {
  projectId: string;
  pluginId: string;
  projectName: string;
  copy: TokenCopy;
  /** The stored account, when only the token changes. */
  fixed: string | null;
  /** The way out, left of Save and test: back to the sign-in, or Cancel. */
  back: ReactNode;
  onSaved: (connection: Connection) => void;
}

const ICONS = [KeyRound, Lock];

function intro(copy: TokenCopy, projectName: string) {
  return (
    <ul className="grid gap-2">
      {copy.intro.map((text, i) => {
        const Icon = ICONS[i] ?? Lock;
        return (
          <li key={text} className="flex max-w-[62ch] items-start gap-2">
            <Icon aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            {text}
          </li>
        );
      })}
      <li className="flex items-start gap-2">
        <Users aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
        <span>Everyone in {projectName} uses this connection.</span>
      </li>
    </ul>
  );
}

function footer(testing: boolean, back: ReactNode) {
  return (
    <CardFooter>
      <p className="text-meta text-ink-muted" role="status">
        {testing ? "Checking the token." : "Nothing is stored until the test passes."}
      </p>
      <span className="flex flex-wrap items-center justify-end gap-2">
        {back}
        <Button type="submit" variant="primary" isPending={testing}>
          {testing ? "Testing" : "Save and test"}
        </Button>
      </span>
    </CardFooter>
  );
}

export function TokenForm({ projectId, pluginId, projectName, copy, fixed, back, onSaved }: Props) {
  const state = useTokenForm({ projectId, pluginId, copy, fixed, onSaved });
  const { values, set, testing, inline, banner } = state;
  return (
    <form onSubmit={state.submit} noValidate className="contents">
      <CardBody className="gap-5">
        {!fixed && intro(copy, projectName)}
        <div
          className={
            fixed ? "grid max-w-[28rem] gap-4" : "border-hairline grid gap-4 border-t pt-5"
          }
        >
          {fixed ? (
            <p>
              {copy.account.label} <code translate="no">{fixed}</code>
            </p>
          ) : (
            <div className="max-w-[28rem]">
              <TokenField
                name="account"
                copy={copy.account}
                value={values.account}
                onChange={(account) => {
                  set({ account });
                }}
                error={inline("account")}
                readOnly={testing}
                inputRef={state.accountRef}
              />
            </div>
          )}
          <div className="max-w-[28rem]">
            <TokenField
              name="secret"
              copy={copy.secret}
              value={values.secret}
              onChange={(secret) => {
                set({ secret });
              }}
              error={inline("secret")}
              readOnly={testing}
              inputRef={state.secretRef}
            />
          </div>
        </div>
        {banner && (
          <Banner
            tone="danger"
            title="The token wasn't saved"
            focusRef={state.bannerRef}
            tabIndex={-1}
          >
            <p>{banner}</p>
          </Banner>
        )}
      </CardBody>
      {footer(testing, back)}
    </form>
  );
}
