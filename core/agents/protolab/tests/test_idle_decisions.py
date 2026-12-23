"""0.6.2, CR-1061: the to-be applies every decision in force, so a decided param it reads
and never uses (into a name nothing reads, or in a bare statement) is refused on the
first reply and waived on the last, when the logic stands."""

from hypothesis import given
from hypothesis import strategies as st

from core.agents.protolab.accept import logic_problems
from core.agents.protolab.checks import decided, idle_decision_problems, key_reads
from core.agents.protolab.tests.test_accept import lint, params
from core.agents.protolab.tests.world import INPUTS, SYSTEM, TO_BE, frame, logic

NAMES = {"rate", "basis", "cap"}
DECIDED = {
    "name": "credit_basis",
    "value": "net",
    "source": {"decision": "D2", "by_option": {"net": "net", "gross": "gross"}},
}
IDLE_TO_BE = TO_BE.replace(
    "    if params['credit_basis'] == 'net':\n",
    "    basis = params['credit_basis']\n    if record['credits_cents']:\n",
)
"""Reads D2's param into a name nothing reads, and nets whatever D2 says."""


def test_a_read_nothing_uses_is_idle_and_a_used_one_isnt() -> None:
    code = (
        "def run(record, params):\n"
        "    basis = params['basis']\n"
        "    params['cap']\n"
        "    rate = params.get('rate')\n"
        "    trace = [{'uses': ['basis', 'cap']}]\n"
        "    return {'outputs': {'pay': record['amount'] * rate}, 'trace': trace}\n"
    )
    # a name in a trace step's uses is no read, so it never makes a read used
    assert key_reads(code, NAMES) == {"basis": False, "cap": False, "rate": True}
    used_too = code.replace("* rate}", "* rate, 'basis': basis}")
    assert key_reads(used_too, NAMES)["basis"]
    twice = code + "\ndef other(p):\n    return p['basis']\n"
    assert key_reads(twice, NAMES)["basis"]  # one used read, on any dict, is a use
    assert key_reads("def run(:", NAMES) == {}


@given(st.sampled_from(sorted(NAMES)))
def test_a_param_used_in_a_condition_is_never_idle(name: str) -> None:
    code = (
        f"def run(record, params):\n    if params['{name}']:\n        return {{}}\n"
        "    return {}\n"
    )
    assert key_reads(code, NAMES) == {name: True}


def test_only_a_decided_or_signed_param_is_checked() -> None:
    f = frame(params=params(credit_basis=DECIDED))
    assert decided(f) == {"credit_basis": "decision D2"}
    assert idle_decision_problems(IDLE_TO_BE, f) == [
        "to_be reads credit_basis (decision D2) and never uses it: apply it in to_be,"
        " since every decision in force holds there"
    ]
    assert idle_decision_problems(IDLE_TO_BE, frame()) == []  # D2 is a question there
    signed = {
        "name": "credit_basis",
        "value": "net",
        "source": {"contract": "CR-1042 v2"},
    }
    assert decided(frame(params=params(credit_basis=signed))) == {
        "credit_basis": "CR-1042 v2"
    }


def test_the_logic_is_refused_on_the_first_reply_and_stands_on_the_last() -> None:
    f = frame(params=params(credit_basis=DECIDED))
    idle = logic(IDLE_TO_BE)
    first = logic_problems(idle, SYSTEM, f, INPUTS, lint)
    assert [p for p in first if "credit_basis" in p] == idle_decision_problems(
        IDLE_TO_BE, f
    )
    last = logic_problems(idle, SYSTEM, f, INPUTS, lint, last=True)
    assert not any("credit_basis" in p for p in last)
    assert not any(
        "never uses" in p for p in logic_problems(logic(), SYSTEM, f, INPUTS, lint)
    )
