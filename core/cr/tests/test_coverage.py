"""Coverage (ADR 0015 §3, §5, §6) without a database: exact refs on the same system,
every version in force there (newest first), changed systems only, a follow-up's parent
through its lineage only, never the CR itself or its follow-ups; the time-bound stale
check; replacement per version and system; the parent's signers on ``changed``; and the
exploration's chosen refs."""

import uuid
from collections.abc import Sequence
from datetime import timedelta

from pydantic import JsonValue

from core.cr import coverage, signoff
from core.cr.contract_build import contract_risk
from core.cr.prototype.reuse import reusable
from core.cr.snapshot import chosen_refs
from core.cr.tests.fixture import CR, DEPTS, KENJI, bundle
from core.cr.tests.simulation_factory import AT, simulation_row
from core.db.cr_rows import ClosedContract, CrRow, ExplorationRow, SimulationRow

REF = "erp:erp/commission.py#compute"
OTHER = "erp:erp/payroll.py#pay"
LEAVE = "erp:erp/hr.py#leave"
ERP = "code:erp"
PLAN = "plan:comp"


def system(
    sid: str = ERP, refs: tuple[str, ...] = (REF,), role: str = "change_target"
) -> dict[str, JsonValue]:
    return {
        "id": sid,
        "label": sid.removeprefix("code:"),
        "roles": [role],
        "touched": [{"ref": r, "kind": "function"} for r in refs],
    }


def closed(
    cr: str,
    *,
    days: int = 1,
    systems: Sequence[JsonValue] | None = None,
    follows: str | None = None,
    inherits: Sequence[coverage.Baseline] = (),
    version: int = 1,
    departments: Sequence[uuid.UUID] = (),
    people: Sequence[uuid.UUID] = (),
) -> ClosedContract:
    return ClosedContract(
        cr_id=cr,
        version=version,
        simulation_id="SIM-0001",
        signed_at=AT + timedelta(days=days),
        systems=list(systems if systems is not None else [system()]),
        inherits=[b.model_dump(mode="json") for b in inherits],
        approved_alone=not departments and not people,
        signer_departments=list(departments),
        signer_people=list(people),
        title=f"{cr} title",
        follows_id=follows,
    )


def base(cr: str, system_id: str = ERP, version: int = 1) -> coverage.Baseline:
    return coverage.Baseline(
        cr=cr, version=version, system=system_id, refs=[REF], closed_at=AT
    )


def own(**changes: object) -> CrRow:
    return CR.model_copy(update={"id": "CR-2000", **changes})


def keys(found: Sequence[coverage.Baseline]) -> list[tuple[str, int, str]]:
    return [b.key for b in found]


def test_exact_refs_on_the_same_system_only() -> None:
    found = coverage.baselines(own(), {ERP: [REF]}, [closed("CR-1042")])
    assert [(b.cr, b.system, b.refs) for b in found] == [("CR-1042", ERP, [REF])]
    assert coverage.baselines(own(), {ERP: [OTHER]}, [closed("CR-1042")]) == []
    assert coverage.baselines(own(), {"code:other": [REF]}, [closed("CR-1042")]) == []


def test_only_systems_the_baseline_changed() -> None:
    reads = closed("CR-1042", systems=[system(role="consumer")])
    assert coverage.baselines(own(), {ERP: [REF]}, [reads]) == []


def test_every_version_in_force_on_a_system_newest_first() -> None:
    """A system is a whole repo: disjoint contracts on it stand side by side."""
    older = closed("CR-1042")
    newer = closed("CR-1050", days=3, systems=[system(refs=(REF, OTHER))])
    found = coverage.baselines(own(), {ERP: [REF, OTHER]}, [older, newer])
    assert keys(found) == [("CR-1050", 1, ERP), ("CR-1042", 1, ERP)]


def test_a_replaced_system_is_not_in_force() -> None:
    parent = closed("CR-1042")
    follow = closed("CR-1061", days=2, follows="CR-1042", inherits=[base("CR-1042")])
    found = coverage.baselines(own(), {ERP: [REF]}, [parent, follow])
    assert keys(found) == [("CR-1061", 1, ERP)]


def test_never_itself_or_its_follow_ups() -> None:
    mine = closed("CR-2000")
    child = closed("CR-2001", follows="CR-2000", days=2)
    grandchild = closed("CR-2002", follows="CR-2001", days=3)
    assert coverage.baselines(own(), {ERP: [REF]}, [mine, child, grandchild]) == []


def test_a_follow_up_always_inherits_the_version_it_follows() -> None:
    parent = closed("CR-1042", systems=[system(refs=(OTHER,))])
    me = own(follows_id="CR-1042", follows_version=1)
    found = coverage.baselines(me, {}, [parent])
    assert [(b.cr, b.refs) for b in found] == [("CR-1042", [])]
    other = own(follows_id="CR-1042", follows_version=2)  # not the closed one
    assert coverage.baselines(other, {}, [parent]) == []


def test_the_parent_comes_through_its_lineage_never_a_neighbour() -> None:
    """The reviewer's case: CR-1050 closed later on the same repo, on hr.py#leave,
    and shares nothing with the follow-up: it inherits CR-1042, not CR-1050."""
    parent = closed("CR-1042")
    neighbour = closed("CR-1050", days=5, systems=[system(refs=(LEAVE,))])
    me = own(follows_id="CR-1042", follows_version=1)
    assert keys(coverage.baselines(me, {ERP: [REF]}, [parent, neighbour])) == [
        ("CR-1042", 1, ERP)
    ]


def test_a_second_follow_up_of_a_partly_replaced_parent() -> None:
    """Question 11: CR-1061 v1 replaced CR-1042 v2's ERPNext; a
    second follow-up of CR-1042 inherits ERPNext from CR-1061 and the plan from
    CR-1042, never CR-1042's replaced ERPNext, and CR-1061's signers, not CR-1042's."""
    finance, engineering = DEPTS["Finance"].id, DEPTS["Engineering"].id
    parent = closed(
        "CR-1042",
        version=2,
        systems=[system(), system(PLAN, refs=())],
        departments=[engineering],
    )
    first = closed(
        "CR-1061",
        days=2,
        follows="CR-1042",
        inherits=[base("CR-1042", version=2)],
        departments=[finance],
    )
    me = own(id="CR-1070", follows_id="CR-1042", follows_version=2)
    found = coverage.baselines(me, {}, [parent, first])  # no shared ref at all
    assert set(keys(found)) == {("CR-1061", 1, ERP), ("CR-1042", 2, PLAN)}
    case = coverage.InheritedCase(
        id="I-01", signed_id="S1", expected={}, result="changed"
    )
    erp = next(b for b in found if b.system == ERP)
    assert (erp.title, erp.signed_by) == ("CR-1061 title", [finance])  # frozen
    joined = signoff.signer_set(
        bundle(cr=me, closed=[parent, first]),
        contract_risk(bundle(), 1),
        [erp.model_copy(update={"scenarios": [case]})],
    )
    assert finance in joined.departments
    assert engineering not in joined.departments


def _sim(baselines: Sequence[coverage.Baseline]) -> SimulationRow:
    cells: dict[str, JsonValue] = {
        "systems": [{"id": ERP, "sources": [{"ref": REF}]}],
        "cells": [],
    }
    held = [b.model_dump(mode="json") for b in baselines]
    return simulation_row("CR-2000", cells=cells, baselines=held)  # started at AT


def test_stale_is_what_closed_after_the_simulation_and_its_snapshot_lacks() -> None:
    sim = _sim([base("CR-1042")])
    me = own()
    before = closed("CR-1042", days=-1)
    assert coverage.stale(bundle(cr=me, closed=[before]), sim) == []
    late = closed("CR-1050", days=3)
    found = coverage.stale(bundle(cr=me, closed=[before, late]), sim)
    assert keys(found) == [("CR-1050", 1, ERP)]
    signed = closed("CR-2000", days=4)  # its own version closed: nothing is stale
    assert coverage.stale(bundle(cr=me, closed=[late, signed]), sim) == []
    assert coverage.stale(bundle(cr=me, closed=[late]), None) == []
    assert coverage.stale_text(found) == (
        "CR-1050 was approved since you simulated; Run again to include its cases"
    )


def test_an_old_simulation_never_reads_stale_for_an_older_close() -> None:
    """A simulation from before ADR 0015 holds ``'[]'``: a contract closed before it
    ran isn't a reason to run again; a replacement closed after it is."""
    sim = _sim([])
    me = own()
    old = closed("CR-1042", days=-2)
    assert coverage.stale(bundle(cr=me, closed=[old]), sim) == []
    swap = closed("CR-1061", days=2, follows="CR-1042", inherits=[base("CR-1042")])
    found = coverage.stale(bundle(cr=me, closed=[old, swap]), sim)
    assert keys(found) == [("CR-1061", 1, ERP)]


def test_replacement_by_version_and_system_and_whole() -> None:
    case = coverage.InheritedCase(
        id="I-01", signed_id="S1", expected={}, result="changed"
    )
    changed = base("CR-1042").model_copy(update={"scenarios": [case]})
    follow = closed("CR-1061", follows="CR-1042", inherits=[changed])
    found = coverage.replaced_by([follow], "CR-1042", 1)
    assert list(found) == [ERP]
    assert (found[ERP].cr, found[ERP].version) == ("CR-1061", 1)
    assert coverage.replaced_by([follow], "CR-1042", 2) == {}  # another version
    parent = closed("CR-1042", systems=[system(), system("code:pay")])
    assert not coverage.wholly(parent, found)
    assert coverage.wholly(parent, [ERP, "code:pay"])
    (event,) = coverage.replacements(follow)
    assert event.cr == "CR-1042"
    assert event.data == {
        "version": 1,
        "by": {"cr": "CR-1061", "version": 1},
        "systems": [ERP],
        "changed": True,
    }


def test_a_changed_baseline_brings_its_frozen_signers_in() -> None:
    finance = DEPTS["Finance"].id
    gone = uuid.uuid4()  # tagged on the parent, no longer in the project
    parent = closed("CR-1042", departments=[finance], people=[KENJI.id, gone])
    case = coverage.InheritedCase(id="I-01", signed_id="S3", expected={})
    same = base("CR-1042").model_copy(
        update={"scenarios": [case.model_copy(update={"result": "same"})]}
    )
    changed = base("CR-1042").model_copy(
        update={"scenarios": [case.model_copy(update={"result": "changed"})]}
    )
    found = bundle(closed=[parent])
    risk = contract_risk(found, 1)
    plain = signoff.signer_set(found, risk)
    assert signoff.signer_set(found, risk, [same]) == plain  # only notified
    joined = signoff.signer_set(found, risk, [changed])
    assert finance in joined.departments
    assert KENJI.id in joined.people
    assert gone not in joined.people  # left the project: lapses
    alone = closed("CR-1042")  # approved alone: an empty frozen set
    assert signoff.signer_set(bundle(closed=[alone]), risk, [changed]) == plain


def _symbol(ref: str) -> dict[str, JsonValue]:
    return {
        "ref": ref, "name": ref.rsplit("#", 1)[1], "symbol_kind": "function",
        "path": ref.partition(":")[2].partition("#")[0], "start_line": 1,
        "end_line": 9, "signature": None, "rank": 1, "why": [], "source": None,
    }  # fmt: skip


def test_the_explorations_chosen_refs_by_system() -> None:
    impact: dict[str, JsonValue] = {
        "connection_id": str(uuid.uuid4()),
        "impact": {
            "commit": "a" * 40,
            "files": [],
            "symbols": [_symbol(REF), _symbol(LEAVE)],
            "touches": [],
            "data_models": [],
        },
    }
    note: dict[str, JsonValue] = {
        "ref": LEAVE, "changes": "unlikely", "why": "Leave isn't pay", "lines": [1, 2],
    }  # fmt: skip
    row = ExplorationRow(
        id=1, cr_id="CR-2000", started_at=AT, ended_at=AT, outcome="ok",
        error_kind=None, systems=[], impact=[impact], agent_run_id=None, notes=[note],
    )  # fmt: skip
    assert chosen_refs(row) == {ERP: [REF]}  # the Explorer's "unlikely" one left out
    assert chosen_refs(None) == {}


def test_the_stale_cards_wording_is_pinned() -> None:
    """The web matches this text until there's a machine code: change both at once."""
    one = [base("CR-1042")]
    two = [*one, base("CR-1050", system_id=PLAN), base("CR-1050")]
    three = [*two, base("CR-1061")]
    assert coverage.stale_text(one) == (
        "CR-1042 was approved since you simulated; Run again to include its cases"
    )
    assert coverage.stale_text(two) == (
        "CR-1042 and CR-1050 were approved since you simulated; Run again to include "
        "their cases"
    )
    assert coverage.stale_text(three) == (
        "CR-1042, CR-1050 and CR-1061 were approved since you simulated; Run again to "
        "include their cases"
    )


def test_a_no_model_reuse_is_refused_while_the_snapshot_is_stale() -> None:
    """QA's D1 (question 10): a keep's re-run copies its source's snapshot, so it is
    taken only while no overlapping contract closed after that source started."""
    prior = simulation_row(fingerprint="a" * 64, basis="b" * 64)  # started at AT
    parent = closed("CR-1042", days=1, systems=[system("code")])  # closed after it
    me = bundle(cr=own(follows_id="CR-1042", follows_version=1), closed=[parent])
    assert reusable(prior, "c" * 64, "b" * 64)  # no bundle: the snapshot isn't read
    assert not reusable(prior, "c" * 64, "b" * 64, me)  # stale: a full run instead
    held = base("CR-1042", "code").model_dump(mode="json")
    fresh = prior.model_copy(update={"baselines": [held]})
    assert reusable(fresh, "c" * 64, "b" * 64, me)  # its snapshot holds the parent
