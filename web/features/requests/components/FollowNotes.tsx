// Under Home's composer while Change this is in play (ADR 0015): a refusal first, then what Send
// does while the link stays; both describe the box, in that order (`followDescribedBy`).
import type { Follow } from "../useChangePrefill";
import { FollowLine } from "./FollowLine";
import { FollowRefused } from "./FollowRefused";

const FOLLOW_ID = "composer-follows";
const REFUSED_ID = "composer-refused";

/** The box's description ids for what FollowNotes shows; undefined for none. */
export const followDescribedBy = ({ link, refusal }: Follow) =>
  [refusal && REFUSED_ID, link && FOLLOW_ID].filter(Boolean).join(" ") || undefined;

export function FollowNotes({ follow }: { follow: Follow }) {
  return (
    <>
      {follow.refusal && <FollowRefused id={REFUSED_ID} refusal={follow.refusal} />}
      {follow.link && <FollowLine id={FOLLOW_ID} link={follow.link} />}
    </>
  );
}
