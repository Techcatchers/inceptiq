"""The Impact contract gaps (ADR 0008 §4): each repo's sync time, why it's stale, why
the reading failed, decision tags from code refs only, and the author question's file."""

import uuid
from datetime import timedelta

import pytest

from core.cr import authors, explore_map, impact_view
from core.cr.question_view import question_out
from core.cr.tests.fixture import AT, SOFIA, bundle, question
from core.cr.tests.test_explore_units import CONN, DONE, REPO, facts, row
from core.db.cr_rows import QuestionRow
from core.db.rows import AuthorFact, RepoSync

A, B, C = "a" * 40, "b" * 40, "c" * 40


def test_a_repos_sync_time_is_kept_with_the_snapshot() -> None:
    synced = AT - timedelta(minutes=3)
    repo = RepoSync(
        connection_id=CONN,
        plugin_id="toy",
        enabled=True,
        health="ok",
        ref=REPO,
        status="ok",
        sha=A,
        error=None,
        finished_at=synced,
    )
    system = explore_map.repo_state(repo)
    assert system.synced_at == synced
    stored = row(systems=[system.model_dump(mode="json")])
    out = impact_view.impact(bundle(explorations=[stored]))
    assert [s.synced_at for s in out.systems] == [synced]
    older = impact_view.impact(bundle(explorations=[row()]))  # stored before 0008
    assert [s.synced_at for s in older.systems] == [None]


def test_stale_names_the_repo_and_its_newest_commit() -> None:
    fresh = impact_view.impact(bundle(explorations=[row()], facts=[facts()]))
    assert (fresh.stale, fresh.stale_repos) == (False, [])
    newer = [
        facts(commit=B, measured_at=AT),
        facts("app/other.py", commit=C, measured_at=AT + timedelta(hours=1)),
    ]
    out = impact_view.impact(bundle(explorations=[row()], facts=newer))
    assert out.stale is True
    assert [r.model_dump() for r in out.stale_repos] == [
        {"object": REPO, "read_commit": A, "latest_commit": C}
    ]


@pytest.mark.parametrize(
    ("changes", "reading", "reason"),
    [
        ({"outcome": "error", "error_kind": "explorer:Timeout"}, "failed", "timeout"),
        (
            {"outcome": "error", "error_kind": "explorer:TimeoutError"},
            "failed",
            "timeout",
        ),
        (
            {"outcome": "error", "error_kind": "explorer:APIConnectionError"},
            "failed",
            "provider_error",
        ),
        ({"outcome": "error", "error_kind": "cancelled"}, "failed", "cancelled"),
        (
            {"outcome": "error", "error_kind": "cancelled", "impact": None},
            "not_run",
            None,
        ),  # cancelled while mapping: the reading never started
        ({"agent_run_id": uuid.uuid4()}, "unreadable", "reply_invalid"),
        ({"outcome": "error", "error_kind": "RuntimeError"}, "not_run", None),
        ({}, "not_run", None),
    ],
)
def test_the_reading_reason_is_a_code(
    changes: dict[str, object], reading: str, reason: str | None
) -> None:
    out = impact_view.impact(bundle(explorations=[row(1, **changes)]))
    assert (out.reading, out.reading_reason) == (reading, reason)


def _from_code(seq: int, ref: str) -> QuestionRow:
    code = {"ref": ref, "lines": [3], "commit": A}
    return question(
        seq, f"code.k{seq}", "Engineering", "asked", given_against={"code": code}
    )


def test_a_file_is_tagged_only_with_the_questions_its_code_raised() -> None:
    raised = [
        _from_code(1, f"{REPO}:app/rates.py#net"),
        _from_code(2, f"{REPO}:app/other.py#gross"),  # a file not in the impact
        question(3, "comp.policy.by", "Finance", "asked"),  # from the request
        question(
            4,
            "code.author_membership.9",
            "Engineering",
            "asked",
            given_against={"code": {"ref": f"{REPO}:app/rates.py", "lines": []}},
        ),
    ]
    out = impact_view.impact(bundle(explorations=[row()], questions=raised))
    assert [
        [(t.key, t.label, t.question_id) for t in f.decisions] for f in out.files
    ] == [[("code.k1", "D1", "Q-1042-01")]]
    untagged = impact_view.impact(bundle(explorations=[row()], questions=[]))
    assert [f.decisions for f in untagged.files] == [[]]


def test_the_author_question_links_its_top_file_and_no_lines() -> None:
    who = AuthorFact(
        author_id=9, display_name="Who", status="unknown", person_id=None, commits=1
    )
    held = [facts(authors=[who])]
    calls: list[tuple[object, ...]] = []

    def line_url(*args: object) -> str:
        calls.append(args)
        return "https://code.test/rates"

    (drafted,) = authors.drafts(bundle(explorations=[row()], facts=held), line_url)
    assert drafted.given_against == {
        "code": {
            "ref": f"{REPO}:app/rates.py",
            "lines": [],
            "commit": A,
            "url": "https://code.test/rates",
        }
    }
    assert calls == [(DONE.system, REPO, A, "app/rates.py", None, None)]
    stored = question(
        5, drafted.key, "Engineering", "asked", given_against=drafted.given_against
    )
    code = question_out(bundle(questions=[stored]), stored, SOFIA.id).code
    assert code is not None
    assert (code.path, code.lines, code.url) == (
        "app/rates.py",
        [],
        "https://code.test/rates",
    )
    (unlinked,) = authors.drafts(bundle(explorations=[row()], facts=held))
    code_ref = unlinked.given_against["code"]
    assert isinstance(code_ref, dict)
    assert code_ref["url"] is None  # no plugin link, no URL
