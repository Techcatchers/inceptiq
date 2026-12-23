"""Change this's prefill (ADR 0015 §2): the parent's text and mentions, less any
department no longer the org's or person no longer one of the project's business users,
so it never makes ``create_cr`` answer 422."""

import uuid

from core.cr import lineage
from core.cr.tests.fixture import CR, DEPTS, PEOPLE, bundle, person
from core.cr.tests.simulation_factory import AT
from core.cr.tests.test_stage import contract


def test_prefill_drops_who_create_cr_would_refuse() -> None:
    gone = person("gone")  # of the org, in no department
    member = next(p for p in PEOPLE.values() if p.departments)
    finance, stranger = DEPTS["Finance"].id, uuid.uuid4()
    cr = CR.model_copy(
        update={
            "auto_route_departments": [finance, stranger],
            "auto_route_people": [member.id, gone.id, uuid.uuid4()],
        }
    )
    signed = contract("signed").model_copy(update={"signed_at": AT})
    people = {**PEOPLE, gone.id: gone}
    out = lineage.prefill(bundle(cr=cr, people=people, contract=signed))
    assert out.text == CR.text
    assert (out.version, out.closed_at) == (1, AT)  # the version it will change
    assert out.auto_route_departments == [finance]
    assert out.auto_route_people == [member.id]
