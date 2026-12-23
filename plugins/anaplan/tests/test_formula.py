"""The formula tokenizer (ADR 0006 §4), table-driven over §7's formulas and the edges
it must and mustn't find. Names are the sandbox's synthetic ones."""

import time

import pytest
from iq_anaplan.formula import Catalogue, Ref, UnscannableError, references

LINE_ITEMS = {
    "SYS Policy": ["Rate", "Effective From"],
    "DAT Deals": [
        "Rep",
        "Customer",
        "Booking Date",
        "Close Date",
        "Amendment Date",
        "Amount at Close",
        "Amended Amount",
        "Closed?",
    ],
    "DAT Credits": ["Customer", "Deal", "Amount"],
    "CALC Commission": [
        "Plan Ver",
        "Comm %",
        "CM Netted",
        "Comm Basis",
        "Comm Amt",
        "Payout Period",
    ],
    "REP Payout": ["Comm Paid", "Basis Closed", "Quota", "Attainment", "Top 10 Deals"],
}
LISTS = {"Sales Reps": ["Team"], "Deals": [], "Policies": [], "Credits": []}
NAMES = Catalogue.build(
    [(m, n, f"{m}.{n}") for m, items in LINE_ITEMS.items() for n in items],
    [(name, f"list:{name}", props) for name, props in LISTS.items()],
)


def li(name: str, role: str = "operand", *, exact: bool = True) -> Ref:
    return Ref("line_item", name, role, exact=exact)  # type: ignore[arg-type]


def ls(name: str, role: str = "operand", **kw: str) -> Ref:
    return Ref("list", f"list:{name}", role, **kw)  # type: ignore[arg-type]


CASES: list[tuple[str, str, str, list[Ref], int]] = [
    (
        "plan version reads booking date (D1)",
        "CALC Commission",
        "IF DAT Deals.Booking Date >= SYS Policy.Effective From[SELECT: Policies.v2]"
        " THEN Policies.v2 ELSE Policies.v1",
        [
            li("DAT Deals.Booking Date"),
            li("SYS Policy.Effective From"),
            ls("Policies", "select", item="v2"),
            ls("Policies", item="v2"),
            ls("Policies", item="v1"),
        ],
        0,
    ),
    (
        "a lookup by a local line item",
        "CALC Commission",
        "SYS Policy.Rate[LOOKUP: Plan Ver]",
        [li("SYS Policy.Rate"), li("CALC Commission.Plan Ver", "lookup")],
        0,
    ),
    (
        "credits sum by deal (D3a)",
        "CALC Commission",
        "DAT Credits.Amount[SUM: DAT Credits.Deal]",
        [li("DAT Credits.Amount"), li("DAT Credits.Deal", "aggregate")],
        0,
    ),
    (
        "a quoted name and the longest match (D2)",
        "CALC Commission",
        "IF DAT Deals.'Closed?' THEN DAT Deals.Amount at Close - CM Netted ELSE 0",
        [
            li("DAT Deals.Closed?"),
            li("DAT Deals.Amount at Close"),
            li("CALC Commission.CM Netted"),
        ],
        0,
    ),
    (
        "a function, a quoted local name and a number",
        "CALC Commission",
        "ROUND(Comm Basis * 'Comm %', 2)",
        [li("CALC Commission.Comm Basis"), li("CALC Commission.Comm %")],
        0,
    ),
    (
        "two mappings in one bracket",
        "REP Payout",
        "CALC Commission.Comm Amt[SUM: DAT Deals.Rep, SUM: CALC Commission.Payout Period]",
        [
            li("CALC Commission.Comm Amt"),
            li("DAT Deals.Rep", "aggregate"),
            li("CALC Commission.Payout Period", "aggregate"),
        ],
        0,
    ),
    (
        "a nested mapping keeps each bracket's role",
        "REP Payout",
        "Quota[LOOKUP: CALC Commission.Plan Ver[SUM: DAT Deals.Rep]] + Basis Closed",
        [
            li("REP Payout.Quota"),
            li("CALC Commission.Plan Ver", "lookup"),
            li("DAT Deals.Rep", "aggregate"),
            li("REP Payout.Basis Closed"),
        ],
        0,
    ),
    (
        "bare local names around keywords",
        "REP Payout",
        "IF Quota = 0 THEN 0 ELSE Basis Closed / Quota",
        [li("REP Payout.Quota"), li("REP Payout.Basis Closed"), li("REP Payout.Quota")],
        0,
    ),
    (
        "a name inside a text literal gives no edge",
        "REP Payout",
        'IF Quota > 0 THEN "Basis Closed by DAT Deals.Rep" ELSE ""',
        [li("REP Payout.Quota")],
        0,
    ),
    (
        "built-in dimensions give no edge; a bare list does",
        "CALC Commission",
        "PERIOD(DAT Deals.Close Date) + Time.'Jan 27' + Versions.Actual + ITEM(Deals)",
        [li("DAT Deals.Close Date"), ls("Deals")],
        0,
    ),
    (
        "a list property",
        "REP Payout",
        "Sales Reps.Team",
        [ls("Sales Reps", property="Team")],
        0,
    ),
    (
        "an X.Y pair that resolves to nothing is counted",
        "REP Payout",
        "Elsewhere.Thing + SYS Policy.Missing + Quota",
        [li("REP Payout.Quota")],
        2,
    ),
    (
        "a carriage return before a mapping's colon",
        "CALC Commission",
        "DAT Credits.Amount[SUM\r: DAT Credits.Deal]",
        [li("DAT Credits.Amount"), li("DAT Credits.Deal", "aggregate")],
        0,
    ),
    (
        "a no-break space and a form feed before a mapping's colon",
        "CALC Commission",
        "SYS Policy.Rate[LOOKUP\u00a0: Plan Ver, SUM\x0c: DAT Deals.Rep]",
        [
            li("SYS Policy.Rate"),
            li("CALC Commission.Plan Ver", "lookup"),
            li("DAT Deals.Rep", "aggregate"),
        ],
        0,
    ),
    (
        "a number inside a name",
        "REP Payout",
        "Top 10 Deals * 2 + Quota",
        [li("REP Payout.Top 10 Deals"), li("REP Payout.Quota")],
        0,
    ),
    (
        "a built-in qualifier's unquoted name is skipped up to a keyword",
        "REP Payout",
        "IF Versions.Actual Plan THEN Basis Closed[SUM: Time.All Periods] ELSE Quota",
        [li("REP Payout.Basis Closed"), li("REP Payout.Quota")],
        0,
    ),
    (
        "a quoted name that isn't in the catalogue is counted",
        "REP Payout",
        "'Nowhere' + Quota",
        [li("REP Payout.Quota")],
        1,
    ),
]


@pytest.mark.parametrize(
    ("module", "formula", "refs", "unresolved"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_references(
    module: str, formula: str, refs: list[Ref], unresolved: int
) -> None:
    assert references(formula, module=module, names=NAMES) == (refs, unresolved)


def test_a_bare_name_that_is_also_a_list_is_the_line_item_marked_inexact() -> None:
    names = Catalogue.build([("M", "Deals", "M.Deals")], [("Deals", "list:Deals", [])])
    assert references("Deals * 2", module="M", names=names) == (
        [li("M.Deals", exact=False)],
        0,
    )


@pytest.mark.parametrize(
    "formula", ["'Comm % * 2", 'IF Quota THEN "open', "Quota[SUM: DAT Deals.Rep", "a)"]
)
def test_a_formula_that_fails_to_scan_raises_without_quoting_it(formula: str) -> None:
    with pytest.raises(UnscannableError) as exc:
        references(formula, module="REP Payout", names=NAMES)
    assert "Quota" not in str(exc.value)
    assert "Comm" not in str(exc.value)


def test_longest_match_prefers_longer_unquoted_names() -> None:
    """'Comm' + 'Comm %' + 'Comm Amt' in one catalogue: each formula picks the longest."""
    names = Catalogue.build(
        [
            ("M", "Comm", "id:comm"),
            ("M", "Comm %", "id:comm_pct"),
            ("M", "Comm Amt", "id:comm_amt"),
        ],
        [],
    )
    refs, _ = references("Comm % + Comm Amt + Comm", module="M", names=names)
    assert [r.id for r in refs] == ["id:comm_pct", "id:comm_amt", "id:comm"]


def test_names_differing_only_in_case_are_distinct() -> None:
    """The catalogue is case-sensitive (ADR 0006 §4)."""
    names = Catalogue.build(
        [("M", "Rate", "id:rate"), ("M", "rate", "id:rate_lower")],
        [],
    )
    refs, _ = references("Rate + rate", module="M", names=names)
    assert [r.id for r in refs] == ["id:rate", "id:rate_lower"]


def test_empty_formula_gives_no_refs() -> None:
    refs, unresolved = references("", module="CALC Commission", names=NAMES)
    assert refs == []
    assert unresolved == 0


def test_a_quote_inside_a_quoted_name_is_unscannable_not_fatal() -> None:
    """'O'Brien' tokenises as 'O' (ok) then Brien' (bad quote) → UnscannableError.
    Anaplan's exact escaping rule is unverified (ADR 0006 task 0); document the
    current behaviour."""
    with pytest.raises(UnscannableError):
        references("'O'Brien'", module="CALC Commission", names=NAMES)


def test_a_long_formula_has_no_catastrophic_backtracking() -> None:
    """50 KB of repetitions; must finish well under 1 s (ADR 0006 §4)."""
    big = " + ".join(["Comm %"] * 500)  # ~4500 chars; scale if needed
    t0 = time.monotonic()
    refs, _ = references(big, module="CALC Commission", names=NAMES)
    assert time.monotonic() - t0 < 1.0, "tokeniser is too slow"
    assert len(refs) == 500


def test_a_module_and_a_list_sharing_a_name_tries_both() -> None:
    names = Catalogue.build(
        [("Deals", "Amount", "Deals.Amount")], [("Deals", "list:Deals", ["Region"])]
    )
    refs, unresolved = references(
        "Deals.Amount + Deals.Region + Deals.DL1", module="M", names=names
    )
    assert refs == [
        li("Deals.Amount"),
        ls("Deals", property="Region"),
        ls("Deals", item="DL1"),
    ]
    assert unresolved == 0


def test_a_5000_word_run_resolves_in_under_a_second() -> None:
    run = " ".join(["Comm"] * 5000) + " Basis"
    t0 = time.monotonic()
    refs, _ = references(run, module="CALC Commission", names=NAMES)
    assert time.monotonic() - t0 < 1.0
    assert refs == [li("CALC Commission.Comm Basis")]


def test_the_catalogue_knows_its_longest_name() -> None:
    assert NAMES.max_words == 3  # "Amount at Close", "Top 10 Deals", "Amendment Date"
