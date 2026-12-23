// "Higher" on the higher side of a section: a flat tag with the
// check icon. None on a tie or both.
import { FlatTag } from "@/ui/flat-tag";
import { Check } from "@/ui/icons";

export function HigherTag() {
  return (
    <FlatTag>
      <Check aria-hidden="true" />
      Higher
    </FlatTag>
  );
}
