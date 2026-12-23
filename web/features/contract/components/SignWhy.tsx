"use client";

// Why a department signs when an earlier contract brought it in (ADR 0015 §5):
// "Why Sales Ops signs: you signed CR-1042's contract v2, and this contract changes 3 of
// its scenarios for ERPNext." and, when a change nothing explains is among them, the amber line with
// See the scenario. Nothing for a department this request involved on its own.
import { andList } from "@/features/requests/question-words";
import { TriangleAlert } from "@/ui/icons";
import { useContractView } from "../context";
import { signWhy } from "../inherits";
import { ContractLink } from "./ContractLink";

export function SignWhy({ departments }: { departments: { id: string; name: string }[] }) {
  const { contract, cr } = useContractView();
  const approver = cr?.behaviour_approval?.by.display_name ?? cr?.owner.display_name;
  return departments.map((department) => {
    const why = signWhy(contract, department.id);
    if (!why) return null;
    const many = why.unexplained.length > 1;
    return (
      <div key={department.id} className="grid gap-3">
        <p className="max-w-[62ch]">
          <strong className="font-medium">Why {department.name} signs:</strong> you signed{" "}
          {why.name}, and this contract changes {why.changed} of its scenarios for {why.systems}.
        </p>
        {why.unexplained.length > 0 && (
          <p className="text-warning flex max-w-[62ch] items-start gap-1.5">
            <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>
              <strong className="font-medium">
                {andList(why.unexplained)} {many ? "change" : "changes"}, and none of this
                request&apos;s decisions explains {many ? "them" : "it"}.
              </strong>{" "}
              <span className="text-ink">
                {approver ? `${approver} approved ${many ? "them" : "it"} as shown. ` : ""}
                <ContractLink tab="overview" focus={why.anchor}>
                  See the {many ? "scenarios" : "scenario"}
                </ContractLink>
              </span>
            </span>
          </p>
        )}
      </div>
    );
  });
}
