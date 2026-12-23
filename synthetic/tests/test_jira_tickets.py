"""The hand-made tickets' checklist (ADR 0011 task 0): the five PRD 07 tickets, the
link CR-1042 needs, and components the projects define."""

from synthetic.jira_tickets import PROJECTS, TICKETS, checklist


def test_the_five_tickets_lead_with_their_prd_names_and_link_validly() -> None:
    names = [t["name"] for t in TICKETS]
    assert sorted(names) == ["CR-0991", "CR-1042", "CR-1043", "CR-1050", "DISP-311"]
    components = {p["key"]: {c["name"] for c in p["components"]} for p in PROJECTS}
    for ticket in TICKETS:
        assert str(ticket["summary"]).startswith(f"{ticket['name']}: ")
        assert set(ticket["components"]) <= components[ticket["project"]]
        for link in ticket["links"]:
            assert names.index(link["to"]) < names.index(ticket["name"])
    assert "relates to DISP-311" in checklist()


def test_the_projects_are_keyed_so_no_jira_key_looks_like_a_cr_id() -> None:
    assert [p["key"] for p in PROJECTS] == ["REQ", "DISP"]
