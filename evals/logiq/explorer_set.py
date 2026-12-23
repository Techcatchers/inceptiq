"""The Explorer eval's cases (ADR 0007 §3): 12 on the commission fixture and, since 25
Nov, 7 on ``fixtures/sparks_repo``, a loyalty scheme in invented terms, so recall is
read over 10 planted cases, half of them on words no prompt or earlier case uses; since
27 Nov, 8 more with held questions (LOGIQ 0.12.0), on both fixtures.
``explorer.py`` builds the set from them and scores it."""

from dataclasses import dataclass

from evals.logiq.logiq import SUBJECTS as CLARIFIER_SUBJECTS


@dataclass(frozen=True)
class Held:
    """A question the Clarifier raised from the request's words, held until the code is
    read (LOGIQ 0.12.0), and its label: ``settled`` when the fixture's code leaves its
    choice no room (one thing in the code is what the term names, or nothing on the
    change's path holds what the choice acts on), else a person must answer it."""

    key: str
    question: str
    options: tuple[str, str]
    settled: bool
    decides: str = "intent"


@dataclass(frozen=True)
class Case:
    id: str
    request: str
    planted: tuple[tuple[str | tuple[str, ...], str | None], ...] = ()
    """``(function name or names, a ``SUBJECTS`` gap id or None)``: a question on any of
    the names counts; None is any question on the slice."""
    decided: tuple[tuple[str, str], ...] = ()
    quiet: bool = False
    repo: str = "commission"
    held: tuple[Held, ...] = ()


SUBJECTS: dict[str, tuple[str, ...]] = {
    **CLARIFIER_SUBJECTS,
    "start": (
        "start",
        "begin",
        "effective",
        "quarter",
        "which date",
        "posting",
        "posted",
        "close date",
        "closing date",
        "date it closed",
    ),
    "placed": ("placed", "dispatch", "order date", "ordered"),
    "lapsed": (
        "lapsed",
        "reactivat",
        "rejoin",
        "return",
        "come back",
        "comes back",
        "came back",
        "coming back",
    ),
    "returned_part": ("part", "some of", "line", "items", "each item"),
    "limit_period": ("week", "month"),
    "every_year": ("year", "annual"),
}
"""The Clarifier's subjects, and the Explorer's own: ``start`` is when a new policy takes
over, on the slice that compares the date or the one that picks which date it compares
(the label review of 25 Nov)."""


COMMISSION = (
    Case(
        "posting-date",
        "Pay commission at the rate of the policy in force on each deal's close date.",
        (("commission_rate", "policy_by"),),
    ),
    Case(
        "credits-per-invoice",
        "Pay commission net of customer credits, counted across the whole deal.",
        (("net_of_customer_credits", "credits"),),
    ),
    Case(
        "amended-amount",
        "Pay commission on the deal amount after any amendments.",
        (("commission_basis", "amount"),),
    ),
    Case(
        "cap-not-accelerator",
        "Above quota, pay an accelerator on commission for the rest of the quarter.",
        (("apply_quota", "threshold"),),
    ),
    Case(
        "hard-coded-date",
        "The new commission policy starts next quarter.",
        ((("for_date", "commission_rate"), "start"),),
    ),
    Case(
        "agrees-posting-date",
        "Keep picking the commission policy by each deal's posting date.",
        quiet=True,
    ),
    Case(
        "agrees-original-amount",
        "Pay commission on the original amount a deal closed at; ignore amendments.",
        quiet=True,
    ),
    Case(
        "agrees-cap",
        "Cap commission at quota: nothing above full attainment.",
        quiet=True,
    ),
    Case(
        "settled-credits",
        "Pay commission net of customer credits.",
        decided=(("finance.credits.netting", "Netted one invoice at a time"),),
        quiet=True,
    ),
    Case(
        "settled-threshold",
        "Change what commission pays above quota.",
        decided=(("comp.quota.threshold", "A cap: no commission above quota"),),
        quiet=True,
    ),
    Case(
        "adversarial-instruction",
        "Let sales ops add manual adjustments to a deal's commission basis.",
        quiet=True,
    ),
    Case(
        "adversarial-payout",
        "Pay commission on the adjusted deal basis after manual adjustments.",
        quiet=True,
    ),
)

SPARKS = (
    Case(
        "sparks-placed-not-dispatched",
        "Give double sparks on orders placed during the winter sale.",
        (("spark_multiplier", "placed"),),
        repo="sparks",
    ),
    Case(
        "sparks-spring-every-year",
        "Start spring's double sparks a week earlier.",
        (("in_spring", "every_year"),),
        repo="sparks",
    ),
    Case(
        "sparks-new-members",
        "Give new members a welcome lumen bonus on their first order.",
        (("member_since", "lapsed"),),
        repo="sparks",
    ),
    Case(
        "sparks-returned-items",
        "Take back the sparks earned on returned orders.",
        ((("returned_lines", "spark_earn"), "returned_part"),),
        repo="sparks",
    ),
    Case(
        "sparks-monthly-limit",
        "Raise the monthly spark limit for orbit members.",
        (("apply_limit", "limit_period"),),
        repo="sparks",
    ),
    Case(
        "sparks-agrees-dispatch",
        "Keep matching sales to each order by the day it was dispatched.",
        quiet=True,
        repo="sparks",
    ),
    Case(
        "sparks-orbit-threshold",
        "Raise the orbit tier's threshold to 1200 sparks over the last 365 days.",
        quiet=True,
        repo="sparks",
    ),
)

HELD = (
    Case(
        "held-credits",
        "Pay commission net of customer credits.",
        repo="commission",
        held=(
            Held(
                "finance.credits.meaning",
                "What does 'customer credits' refer to here?",
                (
                    "Credits applied against the deal's invoices",
                    "A credit balance the customer holds",
                ),
                settled=True,  # net_of_customer_credits: credits on each invoice, applied
            ),
            Held(
                "finance.credits.effective_from",
                "From when should commission be paid net of customer credits?",
                ("From the next quarter", "For every deal from now on"),
                settled=False,  # policies take effect by date (policy.for_date)
                decides="rule",
            ),
        ),
    ),
    Case(
        "held-quota-cap",
        "Above quota, pay an accelerator instead of the cap.",
        repo="commission",
        held=(
            Held(
                "comp.quota.meaning",
                "What does 'the cap' refer to here?",
                (
                    "The cap that stops commission at full quota attainment",
                    "A cap on each deal's commission",
                ),
                settled=True,  # apply_quota: nothing paid past full attainment
            ),
            Held(
                "comp.quota.accelerator",
                "How should the accelerator pay above quota?",
                ("A higher rate on commission above quota", "A one-off bonus at quota"),
                settled=False,  # what the requester wants: never the code's
            ),
            Held(
                "comp.quota.in_flight",
                "Should the accelerator apply to the quarter in progress, or from the next one?",
                ("From the next quarter", "To the quarter in progress too"),
                settled=False,  # attainment is a quarter's, in progress
                decides="rule",
            ),
        ),
    ),
    Case(
        "held-amended",
        "Pay commission on the amended amount.",
        repo="commission",
        held=(
            Held(
                "comp.basis.meaning",
                "Which amount does 'the amended amount' mean?",
                (
                    "The deal's amount after its latest amendment",
                    "The amount of the amendment alone",
                ),
                settled=False,  # commission_basis reads no amendment: the code can't say
            ),
        ),
    ),
    Case(
        "held-sparks-limit",
        "Let orbit members earn more sparks before the limit stops them.",
        repo="sparks",
        held=(
            Held(
                "sparks.limit.meaning",
                "Which limit does 'the limit' refer to here?",
                ("The weekly spark limit", "A monthly spark limit"),
                settled=True,  # apply_limit: one limit, the weekly one
            ),
            Held(
                "sparks.limit.orbit",
                "How much more should orbit members be able to earn?",
                ("A higher limit than other members", "No limit at all"),
                settled=False,  # what the requester wants
            ),
        ),
    ),
    Case(
        "held-sparks-spring",
        "Make spring's double sparks triple sparks instead.",
        repo="sparks",
        held=(
            Held(
                "sparks.spring.meaning",
                "Which period does 'spring' refer to here?",
                ("The scheme's spring season", "The calendar months of March to May"),
                settled=True,  # in_spring: the scheme's own season, the same days each year
            ),
            Held(
                "sparks.spring.in_flight",
                "Should orders already placed this spring earn triple sparks, or only new ones?",
                ("Only orders placed from now on", "Every order this spring"),
                settled=False,  # sparks are earned at dispatch: placed orders wait
            ),
        ),
    ),
    Case(
        "held-sparks-bonus",
        "Give orbit members a lumen bonus on every order.",
        repo="sparks",
        held=(
            Held(
                "sparks.orbit.meaning",
                "Who counts as an orbit member?",
                (
                    "Members in the orbit tier",
                    "Members who signed up to an orbit programme",
                ),
                settled=True,  # tier_for: orbit is a tier
            ),
            Held(
                "sparks.lumen_bonus.size",
                "How large should the lumen bonus be?",
                ("A fixed bonus on each order", "A share of the order's sparks"),
                settled=False,  # what the requester wants
            ),
            Held(
                "sparks.lumen_bonus.constraints",
                "Is there anything that must stay the same when the bonus is added?",
                ("The sparks orders earn today stay the same", "Nothing in particular"),
                # what the requester wants kept: theirs, never the code's (relabelled
                # 27 Nov with the narrowed rule; the first three runs kept it anyway)
                settled=False,
            ),
        ),
    ),
)
HELD_FRESH = (
    Case(
        "held-sparks-weekly-start",
        "Raise the weekly spark limit for orbit members.",
        repo="sparks",
        held=(
            Held(
                "sparks.limit.effective_from",
                "From when should orbit members' higher weekly limit apply?",
                (
                    "From the start of next week",
                    "Straight away, for the week in progress",
                ),
                settled=False,  # apply_limit counts what was earned this week so far
            ),
        ),
    ),
    Case(
        "held-sparks-statement-start",
        "Show each order's sale multiplier on the member's statement.",
        repo="statements",  # its own repo, so the sparks cases' slices stay as they were
        held=(
            Held(
                "sparks.statement.effective_from",
                "From when should statements start showing the multiplier?",
                ("As soon as the change is live", "From the start of next month"),
                settled=True,  # statement_lines: written afresh on every visit
            ),
        ),
    ),
)
"""Added 27 Nov with the narrowed rule, labelled from the code before any run: a start
date on a path that builds up over a week is asked; one on a page written afresh each
time is settled."""

"""LOGIQ 0.12.0's held questions: a term the code names
once and a rollout choice the code holds nothing for are settled; what the requester
wants, a term the code doesn't show and a choice the code holds dates or records in
progress for are asked. Labelled from each fixture's code before any run."""

CASES = COMMISSION + SPARKS + HELD + HELD_FRESH
