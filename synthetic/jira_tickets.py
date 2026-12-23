"""The synthetic tickets for the team's Jira Free site (ADR 0011 §10, task 0; PRD 07 §1),
created **by hand**: INCEPTIQ never writes to the site before ADR 0011 §9's opt-in.
Standard library only.

``python -m synthetic.jira_tickets`` prints the checklist in creation order. The site
assigns the keys (``REQ-1``, ``DISP-1``…: projects ``REQ`` and ``DISP``, so a Jira key
never looks like INCEPTIQ's own CR IDs); each ticket's PRD name leads its summary, so
the story still reads CR-1042. Every person is an env user mapped in Business profile
(their account ID under ``identities``), so a reporter maps to an owner. All of it is
synthetic: no real company, person or deal.
"""

import argparse
import json

PROJECTS = [
    {
        "key": "REQ",
        "name": "Change Requests",
        "components": [
            {"name": "Payouts", "lead": "Finance head"},
            {"name": "Credits", "lead": "Finance head"},
        ],
    },
    {
        "key": "DISP",
        "name": "Disputes",
        "components": [
            {"name": "Rep disputes", "lead": None},
        ],
    },
]
"""Company-managed projects, so components exist on Jira Free."""

TICKETS = [
    {
        "name": "CR-0991",
        "project": "REQ",
        "type": "Task",
        "status": "Done",
        "reporter": "Finance head",
        "summary": "CR-0991: Customer credits reduce the commission basis",
        "description": "Decided as D-0142 by the comp owner and the Finance head on"
        " 12 Mar 2026.",
        "components": ["Credits"],
        "links": [],
    },
    {
        "name": "DISP-311",
        "project": "DISP",
        "type": "Task",
        "status": "In Progress",
        "reporter": "Rep R-017",
        "summary": "DISP-311: Why am I $6,000 short?",
        "description": "My Q4 payout on DL-4471 is $6,000 below my calculation. R-017.",
        "components": ["Rep disputes"],
        "links": [],
    },
    {
        "name": "CR-1042",
        "project": "REQ",
        "type": "Task",
        "status": "To Do",
        "reporter": "Requirement owner (Sales leadership)",
        "summary": "CR-1042: Pay 8% commission on closed deals, net of customer"
        " credits, from next quarter",
        "description": "Pay 8% commission on closed deals, net of customer credits,"
        " from next quarter.",
        "components": ["Payouts"],
        "links": [{"type": "relates to", "to": "DISP-311"}],
    },
    {
        "name": "CR-1043",
        "project": "REQ",
        "type": "Task",
        "status": "To Do",
        "reporter": "Requirement owner (Sales leadership)",
        "summary": "CR-1043: From Q2, the accelerator above 120% of quota rises to 2x",
        "description": "From Q2, the accelerator above 120% of quota rises to 2x.",
        "components": ["Payouts"],
        "links": [],
    },
    {
        "name": "CR-1050",
        "project": "REQ",
        "type": "Epic",
        "status": "Backlog",
        "reporter": "CIO",
        "summary": "CR-1050: Move commission calculation out of the planning model"
        " into a dedicated comp platform",
        "description": "Move commission calculation out of the planning model into a"
        " dedicated comp platform.",
        "components": [],
        "links": [],
    },
]
"""In creation order: CR-0991 first, so the history ticket has the lowest REQ key."""


def checklist() -> str:
    lines = ["Projects:"]
    for project in PROJECTS:
        lines.append(f"  {project['key']}  {project['name']}")
        lines += [
            f"    component {c['name']} (lead: {c['lead'] or 'none'})"
            for c in project["components"]
        ]
    lines.append("Tickets, in this order:")
    for number, ticket in enumerate(TICKETS, start=1):
        links = ", ".join(f"{link['type']} {link['to']}" for link in ticket["links"])
        lines.append(
            f"  {number}. [{ticket['project']}] {ticket['type']}, {ticket['status']},"
            f" reported by {ticket['reporter']}: {ticket['summary']}"
            + (f" (link: {links})" if links else "")
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="The synthetic tickets to create by hand."
    )
    parser.add_argument("--json", action="store_true", help="the data as JSON")
    args = parser.parse_args()
    out = json.dumps({"projects": PROJECTS, "tickets": TICKETS}, indent=2)
    print(out if args.json else checklist())  # noqa: T201 - a CLI's output


if __name__ == "__main__":
    main()
