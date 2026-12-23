// CR-1042's replies after exploration, one per NotReadMark state (ADR 0011 §6): a comment on REQ-7
// in Jira and a reply typed here, each either stored only or re-read by LOGIQ.
import { SOFIA } from "./cr1042";
import { entry } from "./cr1042-tabs";
import type { S } from "./fixtures";

const sofia: S["Actor"] = {
  kind: "person",
  id: SOFIA.id,
  name: SOFIA.display_name,
  role: "requirement owner",
};

export const JIRA_ENTRIES: S["Entry"][] = [
  entry([40, "10:41", null, "On a split deal, each rep is paid the 8% on their share."], sofia, {
    source_system: "jira",
    read: true,
  }),
  entry([41, "10:44", null, "Credits count only when Finance tagged them to the deal."], sofia, {
    read: true,
  }),
  entry(
    [
      42,
      "10:58",
      null,
      "Renewals booked in the same quarter should count as new business for the 8%. Finance agreed on the call this morning.",
    ],
    sofia,
    { source_system: "jira", read: false },
  ),
  entry(
    [
      43,
      "11:06",
      null,
      "One more thing: partner-sourced deals should pay the same 8%, not the old partner rate.",
    ],
    sofia,
    { read: false },
  ),
];
