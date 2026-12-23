// A close call between PROTOLAB's two runs on CR-1042 (ADR 0012 §12.8): the blocking `reading.<system>`
// question code asks the requester, with each run's reading priced by the sandbox. Synthetic.
import { at, d4, FINGERPRINT, SOFIA } from "./cr1042";
import type { S } from "./fixtures";

/** A reading priced by the sandbox: its figure on each case the two runs read differently. */
const priced = (s3: number, s5: number): S["Priced"] => ({
  figure: s3,
  unit: "USD cents",
  spread: null,
  changed_share: 0.25,
  relative_spread: 0.05,
  simulation_id: "SIM-0031",
  fingerprint: FINGERPRINT,
  cases: [
    { scenario: "S3", output: "payout_cents", figure: s3, unit: "USD cents", to_be: true },
    // On S5 only today's payout differs between the readings: never read as after the change.
    { scenario: "S5", output: "payout_cents", figure: s5, unit: "USD cents", to_be: false },
  ],
  differ: 2,
  of: 8,
});

export const CLOSE_CALL: S["QuestionOut"] = {
  ...d4(null),
  id: "Q-1042-09",
  label: "D6",
  key: "reading.erpnext",
  text: "The two runs read Commission code differently on 2 cases. Which is right?",
  why: "DL-4471 is paid differently depending on which reading is right: S3 and S5 net their credits before the rate in Run 1, after it in Run 2.",
  status: "asked",
  department: null,
  routed_to: [SOFIA],
  routing_reason: "a close call is the requester's",
  asked_at: at("10:14"),
  options: [
    {
      id: "1",
      label: "Run 1's reading",
      text: "Credits are netted from the deal amount before the 8% rate applies.",
      consequence: null,
      priced: priced(1_920_000, 180_000),
    },
    {
      id: "2",
      label: "Run 2's reading",
      text: "The 8% rate applies to the full amount; credits come off the commission afterwards.",
      consequence: null,
      priced: priced(2_016_000, 240_000),
    },
  ],
};
