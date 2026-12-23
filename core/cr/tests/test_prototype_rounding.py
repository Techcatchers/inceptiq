"""Code rounds a to-be's decimal output where the sandbox's results become a cell's
(0.7.0, CR-1063's SIM-0048), and never the as-is, which is today's code: two runs that
differ below the declared places agree, the sweep's alternatives round under their own
params, conformance compares today's real figure with the signed rounded one, a
signed contract from before 0.7.0 reads the rounding alone as ``same``, the trace keeps
the logic's figure and names the rule, and a frame let through without its rule stays
unrounded with its refusals kept. Scripted models and the stand-in sandbox; no
database."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import JsonValue

from core.agents.protolab.figures import allowed_figures
from core.agents.protolab.schemas import Cell, Execution, Matrix, Run, RunCell, Traces
from core.agents.protolab.tests.test_rounding import SHARE, decimal_frame
from core.agents.protolab.tests.world import AS_IS, INPUTS, SYSTEM, TO_BE, logic
from core.cr import conformance, flow_trace
from core.cr.coverage import Baseline, InheritedCase
from core.cr.prototype import derive, inherited
from core.cr.prototype.execute import execute
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.tests.test_inherited import baseline_sim, gathered, source
from core.cr.tests.test_prototype_pipeline import FakeSandbox, as_is, to_be
from core.cr.tests.test_two_runs import scripted, two_replies

pytestmark = pytest.mark.anyio
ONE = TO_BE + "# run one\n"
TWO = TO_BE + "# run two\n"
"""Two runs' to-be: the same programs, a share that differs below 2 places."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _sharing(fn: Any, share: Decimal) -> Any:
    def run(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        got = fn(record, params)
        step = {"step": 2, "label": "Share", "node": "share", "value": str(share)}
        return {
            "outputs": {**got["outputs"], "share": share},
            "trace": [*got["trace"], {**step, "uses": [1]}],
        }

    return run


def _box(today: str = "0E-26", after: str = "0E-26") -> FakeSandbox:
    """The real sandbox gives a decimal output as a ``Decimal``, its exponent kept."""
    box = FakeSandbox()
    box.programs |= {
        AS_IS: _sharing(as_is, Decimal(today)),
        ONE: _sharing(to_be, Decimal(after)),
        TWO: _sharing(to_be, Decimal("0.000000000001")),
    }
    return box


async def _simulate(monkeypatch: pytest.MonkeyPatch, frames: list[str]) -> Any:
    replies = two_replies(run1=ONE, run2=TWO)
    replies["workhorse", "frame"] = list(frames)
    with scripted(monkeypatch, replies):
        return await simulate_inputs(
            Read(INPUTS, ["acme/comp"]), cast("Any", _box()), "t" * 32, two=True
        )


async def test_runs_that_differ_below_the_places_agree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _simulate(monkeypatch, [decimal_frame().model_dump_json()])
    assert (done.outcome, done.frame_refused) == ("ok", None)
    assert {c.agreement for c in done.matrix.cells} == {"agree"}
    for run in done.runs:
        for cell in run.cells:
            assert cell.as_is.outputs["share"] == "0"  # today's 0E-26, never rounded
            assert cell.to_be.outputs["share"] == "0.00"
    # the trace keeps the logic's own figures: only the to-be's outputs are code's
    last = done.runs[1].cells[0].to_be.trace[-1]
    assert last["value"] == str(Decimal("0.000000000001"))


async def test_a_frame_let_through_without_its_rule_stays_unrounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No invented default (rule 7): the first reply is refused for the missing rule,
    the last is waived, the output is only written plainly, and the problem is kept as
    the simulation's refusals (``store.finish``) and in the eval's failures file."""
    unruled = decimal_frame(SHARE).model_dump_json()
    done = await _simulate(monkeypatch, [unruled, unruled])
    assert done.outcome == "ok"
    assert done.first_refused >= 1
    (problem,) = derive.refusals(done.frame_refused) or []
    assert problem.startswith("output share is a decimal: give its rounding")
    one, two = (r.cells[0].to_be.outputs["share"] for r in done.runs)
    assert (one, two) == ("0", "0.000000000001")  # 0E-26 written plainly, unrounded
    assert any("share" in c.differs for c in done.matrix.cells)


async def test_the_sweep_rounds_each_alternative_under_its_own_params() -> None:
    """The to-be's 0.005 is 0.01 half up at 2 places, 0.0050 at 4 and 0.00 floored:
    each alternative moves the figure, so check 5 and the guess check see it."""
    built = decimal_frame()
    ran = await execute(
        cast("Any", _box("0.004", "0.005")),
        built,
        logic(ONE),
        SYSTEM,
        [("share_places", [4]), ("share_mode", ["floor"])],
        allowed_figures(built, INPUTS.sources()),
    )
    assert ran.problems == []
    by_param = {(k[1], v["share"]) for k, v in ran.alts.items() if v}
    assert by_param == {("share_places", "0.0050"), ("share_mode", "0.00")}
    today = {(c.as_is.outputs or {}).get("share") for c in ran.cells}
    after = {(c.to_be.outputs or {}).get("share") for c in ran.cells}
    assert (today, after) == ({"0.004"}, {"0.01"})  # the as-is is today's code


async def test_conformance_compares_today_s_real_figure() -> None:
    """Act 6 re-runs today's code, never rounded by the requested rule: code that
    forgets the rounding (0.004 today) fails a signed 0.00. A to-be signed before 0.7.0
    kept its exponent form, and still matches the plain figure a run gives now."""
    built = decimal_frame()
    ran = await execute(
        cast("Any", _box("0.004")),
        built,
        logic(ONE),
        SYSTEM,
        [],
        allowed_figures(built, INPUTS.sources()),
    )
    today = ran.cells[0].as_is.outputs
    assert today is not None
    assert not conformance.matches({"share": "0.00"}, today)
    assert conformance.matches({"share": "0.004"}, today)
    assert conformance.matches({"share": "0E-26"}, {"share": "0"})


AT = datetime(2026, 11, 20, tzinfo=UTC)
SIGNED = InheritedCase(
    id="I-01", signed_id="S1", expected={"share": "0.01825741858350553711523232609"}
)


def _shown(share: str, uses: list[int | str] | None = None) -> Matrix:
    step: dict[str, JsonValue] = {
        "step": 1, "label": "Share", "node": "share", "value": share,
        "uses": cast("list[JsonValue]", uses or []),
    }  # fmt: skip
    return Matrix(
        systems=[],
        cells=[
            Cell(
                scenario="I-01", system=SYSTEM.ref.id, agreement="agree", picked=0,
                as_is=None, to_be={"share": share},
                trace=Traces(to_be=[step]),
            )
        ],
    )  # fmt: skip


def _entry(**changes: Any) -> Baseline:
    return Baseline(
        cr="CR-1042", version=2, system=SYSTEM.ref.id, refs=[], closed_at=AT,
        scenarios=[SIGNED], **changes,
    )  # fmt: skip


def test_a_contract_signed_before_0_7_0_reads_its_rounding_alone_as_same() -> None:
    """ADR 0015: its unrounded figure is rounded by this frame's rule first."""
    built = decimal_frame()
    (old,) = inherited.compare([_entry(unruled=["share"])], _shown("0.02"), {}, built)
    assert old.scenarios[0].result == "same"
    (ruled,) = inherited.compare([_entry()], _shown("0.02"), {}, built)
    assert ruled.scenarios[0].result == "changed"  # it signed its own rule: as signed
    (moved,) = inherited.compare([_entry(unruled=["share"])], _shown("0.03"), {}, built)
    assert moved.scenarios[0].result == "changed"


def test_join_marks_the_outputs_a_pinned_frame_rounds_by_no_rule() -> None:
    sim = baseline_sim()
    assert sim.frame is not None
    outputs = cast("list[JsonValue]", sim.frame["outputs"])
    unruled = sim.model_copy(
        update={"frame": {**sim.frame, "outputs": [*outputs, SHARE]}}
    )
    _, (entry,) = inherited.join(gathered(), [source(sim=unruled)], ())
    assert entry.unruled == ["share"]


def test_a_changed_rounding_rule_explains_the_case() -> None:
    """Code rounds by the rule's params, so no trace uses them: one this CR's own words
    changed explains the outputs it rounds."""
    built = decimal_frame()
    entry = _entry(explains={"share_places": "share_places"})
    (got,) = inherited.compare([entry], _shown("0.02"), {}, built)
    assert (got.scenarios[0].result, got.scenarios[0].explained_by) == (
        "changed",
        ["share_places"],
    )
    gone = _entry(explains={"share_places": "share_places"}, unruled=["share"])
    (old,) = inherited.compare([gone], _shown("0.03"), {}, built)
    assert old.scenarios[0].explained_by == []  # no rule signed: rounding moved nothing


def test_the_trace_matches_the_rounded_output_and_names_the_rule() -> None:
    """The to-be's last step keeps the logic's 0.004; its output reads 0.00, so the
    step is matched to the output as code rounded it, and the output names the rule."""
    step: dict[str, JsonValue] = {
        "step": 1, "label": "Share", "node": "x", "value": "0.004", "uses": [],
    }  # fmt: skip
    cell = RunCell(
        scenario="S1",
        system=SYSTEM.ref.id,
        as_is=Execution(
            outputs={"commission_cents": 1, "share": "0.004"}, trace=[step]
        ),
        to_be=Execution(outputs={"commission_cents": 1, "share": "0.00"}, trace=[step]),
    )
    run = Run(model="workhorse", ok=True, code_hash="0" * 64, logic=[], cells=[cell])
    pinned = conformance.Pinned(
        frame=decimal_frame(),
        matrix=Matrix(systems=[], cells=[]),
        runs=[run],
        picks={SYSTEM.ref.id: 0},
        records={},
    )
    rules = {"share": (2, "half_up")}
    matched = flow_trace._computed("0.004", {"share": "0.00"}, pinned, rules)  # pyright: ignore[reportPrivateUsage] - the matcher alone
    assert matched == "ratio"  # the share's unit, matched as code rounded it
    (one,) = flow_trace.trace(pinned)
    share = next(o for o in one.outputs if o.name == "share")
    assert share.rounded == "Rounded half up to 2 decimal places"
    cents = next(o for o in one.outputs if o.name == "commission_cents")
    assert cents.rounded is None
