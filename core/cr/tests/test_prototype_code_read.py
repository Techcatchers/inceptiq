"""PROTOLAB reads a CR's chosen functions by ref, never by a fresh search (ADR 0016 §2,
task 6): a search with the request's words would lose what the Linker found through
the code's own words."""

import uuid
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from core.agents.protolab.accept import frame_problems
from core.agents.protolab.inputs import Inputs, SystemIn
from core.agents.protolab.structure_check import NO_DATABASE
from core.agents.protolab.tests.test_no_database import FIELD, LANGUAGES
from core.agents.protolab.tests.test_structure import framed
from core.cr.prototype import inputs
from core.cr.snapshot import System
from core.knowledge.impact import ImpactFile, ImpactSymbol

pytestmark = pytest.mark.anyio
REPO = "acme/comp"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _symbol(name: str, rank: int | None, repo: str = REPO) -> ImpactSymbol:
    return ImpactSymbol(
        ref=f"{repo}:app/pay.py#{name}",
        name=name,
        symbol_kind="function",
        path="app/pay.py",
        start_line=10,
        end_line=12,
        signature=None,
        rank=rank,
        why=[],
        source=f"def {name}():\n    return 0\n",
    )


def _system(repo: str) -> System:
    return System(
        connection_id=uuid.uuid4(),
        system="code",
        object=repo,
        state="done",
        commit="abc123",
        error=None,
    )


async def _read(
    monkeypatch: pytest.MonkeyPatch,
    chosen: Sequence[ImpactSymbol],
    found: Sequence[System],
    *,
    touched: Sequence[ImpactSymbol] = (),
    unlikely: dict[str, Any] | None = None,
    data_models: Sequence[ImpactFile] = (),
) -> tuple[list[SystemIn], list[str], list[list[str]]]:
    """``inputs._code`` on a stored exploration, with the code index faked: the refs
    asked for by ``by_ref``, and never a fresh search."""
    mapped = [
        SimpleNamespace(
            impact=SimpleNamespace(
                symbols=[*chosen, *touched], data_models=list(data_models)
            )
        )
    ]
    asked: list[list[str]] = []
    held = {s.ref: s for s in chosen}

    async def by_ref(db: Path, refs: Sequence[str], *, repo: str) -> list[ImpactSymbol]:
        del db, repo
        asked.append(list(refs))
        return [held[r].model_copy(update={"rank": None}) for r in refs]

    async def text_db(org_id: uuid.UUID, project_id: uuid.UUID, system: System) -> Path:
        del org_id, project_id, system
        return Path("db")

    async def searched(*args: object, **kwargs: object) -> None:
        raise AssertionError("PROTOLAB must not search again")

    fakes: dict[str, object] = {
        "snapshot": lambda _rows: object(),  # pyright: ignore[reportUnknownLambdaType]
        "mapped": lambda _row: mapped,  # pyright: ignore[reportUnknownLambdaType]
        "notes": lambda _row: unlikely or {},  # pyright: ignore[reportUnknownLambdaType]
        "systems": lambda _row: list(found),  # pyright: ignore[reportUnknownLambdaType]
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(inputs, name, fake)
    monkeypatch.setattr(inputs.explore_map, "text_db", text_db)
    monkeypatch.setattr(inputs.impact, "by_ref", by_ref)
    monkeypatch.setattr(inputs.impact, "what_it_touches", searched)
    bundle = SimpleNamespace(
        explorations=[],
        cr=SimpleNamespace(org_id=uuid.uuid4(), project_id=uuid.uuid4()),
    )
    out, read = await inputs._code(cast("Any", bundle))  # pyright: ignore[reportPrivateUsage]
    return out, read, asked


async def test_the_chosen_functions_are_read_by_ref_keeping_their_rank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chosen = [_symbol("net", 2), _symbol("gross", 1), _symbol("old", 3)]
    unlikely = {chosen[2].ref: SimpleNamespace(changes="unlikely")}
    out, read, asked = await _read(
        monkeypatch,
        chosen,
        [_system(REPO)],
        touched=[_symbol("helper", None)],  # touched, not chosen
        unlikely=unlikely,
    )
    assert asked == [[chosen[0].ref, chosen[1].ref]]  # unlikely and touched left out
    assert read == [REPO]
    (sent,) = out
    assert sent.ref.id == f"code:{REPO}"
    assert [p.ref for p in sent.pieces] == [chosen[1].ref, chosen[0].ref]  # by rank
    assert not sent.data_model


async def test_a_repo_whose_index_holds_a_doctype_has_a_data_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ERPNext keeps its schema in doctype JSON, never in a sent slice: the code index's
    ``data_models`` say it has one, so check 9 lets the frame propose a column
    (CR-1061)."""
    erp, lyrics = "acme/erpnext", "acme/lyrics"
    doctype = ImpactFile(
        object=erp,
        path="erpnext/selling/doctype/sales_order/sales_order.json",
        rank=1,
        why=[],
    )
    chosen = [_symbol("make_invoice", 1, erp), _symbol("rank", 1, lyrics)]
    out, _, _ = await _read(
        monkeypatch, chosen, [_system(erp), _system(lyrics)], data_models=[doctype]
    )
    flags = {s.ref.id: s.data_model for s in out}
    assert flags == {f"code:{erp}": True, f"code:{lyrics}": False}
    proposing = framed(LANGUAGES, FIELD)
    with_erp = Inputs(request="r", card="{}", systems=tuple(out))
    assert NO_DATABASE not in frame_problems(proposing, with_erp)
    lyrics_only = Inputs(request="r", card="{}", systems=(out[1],))
    assert NO_DATABASE in frame_problems(proposing, lyrics_only)
