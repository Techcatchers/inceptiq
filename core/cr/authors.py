"""The ``code.author_membership`` question (ADR 0007 §5): is a git author who wrote the
code a change lands in one of the org's people? Raised by code for each ``unknown``
author of the impact set; its answer sets the author's status, which decides who is
Responsible. It is about the code, not the behaviour: no consequence, no fingerprint.

Note: one option per profile person suits a profile of about ten; beyond that the
card needs a search box. Two open CRs can each ask about the same author until one is
answered.
"""

import uuid

from pydantic import JsonValue

from core.cr.asking import Draft
from core.cr.bundle import Bundle, load
from core.cr.impact_view import LineUrl, linker
from core.cr.loop import current_fingerprint, score
from core.cr.snapshot import Where, snapshot, systems, unknown_authors
from core.db import Session
from core.db.cr_rows import CrRow, DecisionRow, QuestionRow
from core.db.repos import graph
from core.db.rows import AuthorStatus

KEY = "code.author_membership."
MEMBER = "member:"
OUTSIDE: dict[AuthorStatus, str] = {
    "external_accountable": "No: someone outside the org who is accountable for it",
    "external_not_accountable": "No: someone outside the org, not accountable for it",
}


def is_author_question(key: str) -> bool:
    return key.startswith(KEY)


def _option(option_id: str, text: str) -> JsonValue:
    return {"id": option_id, "text": text, "rules": None, "consequence": None}


def _code(bundle: Bundle, where: Where, line_url: LineUrl | None) -> JsonValue:
    """The author's highest-ranked file at the snapshot's commit, linked by the code
    plugin: a file, no lines, since no blame is kept (ADR 0008 §4)."""
    snap = snapshot(bundle.explorations)
    obj, path = where
    system = (
        next((s for s in systems(snap) if s.object == obj and s.state == "done"), None)
        if snap
        else None
    )
    return {
        "ref": f"{obj}:{path}",
        "lines": [],
        "commit": system.commit if system else None,
        "url": linker(system, line_url)(path, None, None),
    }


def drafts(bundle: Bundle, line_url: LineUrl | None = None) -> list[Draft]:
    """One draft per ``unknown`` author of the snapshot's impact set the CR doesn't
    already ask about; non-blocking, the dev lead's to decide, so proposed to the
    requester first (ADR 0010 §1). ``line_url`` is
    ``Registry.line_url``: the stored link is pinned to a commit, so it never moves."""
    asked = {q.key for q in bundle.questions}
    people = sorted(bundle.people.values(), key=lambda p: p.display_name)
    choices = [_option(f"{MEMBER}{p.id}", f"Yes, {p.display_name}") for p in people]
    choices += [_option(status, text) for status, text in OUTSIDE.items()]
    out: list[Draft] = []
    for author, paths in unknown_authors(snapshot(bundle.explorations), bundle.facts):
        key = f"{KEY}{author.author_id}"
        if key in asked:
            continue
        more = f" and {len(paths) - 1} more files" if len(paths) > 1 else ""
        top = paths[0][1]
        out.append(
            Draft(
                key=key,
                scope={},
                text=f"Is {author.display_name}, who wrote much of {top}{more}, "
                "one of our people?",
                detector="unknown_author",
                why="The people who own the code this change lands in are Responsible "
                "for building it.",
                blocking=False,
                options=choices,
                needs_authority=True,  # the dev lead's fact (ADR 0010 §1)
                given_against={"code": _code(bundle, paths[0], line_url)},
            )
        )
    return out


def status_of(option_id: str) -> tuple[AuthorStatus, uuid.UUID | None]:
    """An option's ID as the status it sets.

    Raises:
        ValueError: it isn't one of this question's option IDs.
    """
    if option_id.startswith(MEMBER):
        return "member", uuid.UUID(option_id.removeprefix(MEMBER))
    for status in OUTSIDE:
        if option_id == status:
            return status, None
    msg = f"{option_id!r} isn't an author-membership option"
    raise ValueError(msg)


async def apply(
    session: Session,
    cr: CrRow,
    question: QuestionRow,
    decided: DecisionRow,
    option_id: str | None,
) -> None:
    """A confirmed answer: write the author's status, then re-score, since the owners
    changed (the fingerprint doesn't)."""
    if option_id is None:
        return  # refused before it got here: free text isn't an answer to this one
    status, person = status_of(option_id)
    await graph.set_author_status(
        session,
        cr.org_id,
        int(question.key.removeprefix(KEY)),
        status=status,
        person_id=person,
        decided_by=decided.decided_by,
        decided_at=decided.decided_at,
        decision_id=decided.id,
    )
    bundle = await load(session, cr)
    await score(session, bundle, cr.fingerprint or current_fingerprint(bundle))
