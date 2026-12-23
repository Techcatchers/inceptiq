"""``IQ_PLUGINS_ENABLED`` parsing (ADR 0003 §1): the setting accepts
comma-separated IDs, JSON lists with double or single quotes, and an empty value.
Malformed input is rejected clearly; _plugin_ids raises ValueError with the standard
message so the validator surfaces it at Settings construction time.

These are pure unit tests: they exercise the parsing function directly, with no DB and
no network.
"""

import os
import re

import pytest

from core.settings import PLUGINS_FORM, _plugin_ids  # type: ignore[reportPrivateUsage]

# ---------------------------------------------------------------------------
# Valid forms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Single ID, bare string
        ("crm", ("crm",)),
        # Comma-separated
        ("crm,erp", ("crm", "erp")),
        # Comma-separated with spaces
        ("crm, erp", ("crm", "erp")),
        # JSON list, double quotes
        ('["crm"]', ("crm",)),
        ('["crm","erp"]', ("crm", "erp")),
        ('["crm", "erp"]', ("crm", "erp")),
        # JSON list, single quotes (ADR 0003 §1 explicit requirement)
        ("['crm']", ("crm",)),
        ("['crm','erp']", ("crm", "erp")),
        # Empty string → no plugins
        ("", ()),
        # JSON empty list → no plugins
        ("[]", ()),
        # Underscore in plugin ID (crm_cua)
        ("crm_cua", ("crm_cua",)),
    ],
)
def test_plugins_enabled_accepts_valid_forms(
    value: str, expected: tuple[str, ...]
) -> None:
    assert _plugin_ids(value) == expected


# ---------------------------------------------------------------------------
# Default / non-string input
# ---------------------------------------------------------------------------


def test_plugins_enabled_default_tuple_is_empty() -> None:
    """The unset default is the empty tuple, which the validator passes through."""
    assert _plugin_ids(()) == ()


def test_plugins_enabled_non_string_raises() -> None:
    """The env always gives a string; any other type is a programming error."""
    with pytest.raises(ValueError, match=re.escape(PLUGINS_FORM)):
        _plugin_ids(["crm"])


# ---------------------------------------------------------------------------
# Malformed forms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "[crm",  # bracket not closed: missing closing ]
        "crm,,erp",  # empty item between commas
        "crm,",  # trailing comma leaves empty item
        ",crm",  # leading comma leaves empty item
        "123",  # starts with digit: not a valid plugin ID
        "crm!",  # contains non-identifier character
        "g hub",  # contains space inside an ID
    ],
)
def test_plugins_enabled_rejects_malformed(value: str) -> None:
    with pytest.raises(ValueError, match=re.escape(PLUGINS_FORM)):
        _plugin_ids(value)


def test_plugins_enabled_bare_bracket_list_is_accepted_leniently() -> None:
    """``[crm]`` (bare unquoted item) is accepted by the parser's strip('\"\\'')'
    step, producing the same result as ``["crm"]``.  This is intentional leniency:
    the parser is not a strict JSON parser, and the behaviour is harmless."""
    assert _plugin_ids("[crm]") == ("crm",)


# ---------------------------------------------------------------------------
# DOTENV_DISABLED guard: verify the root conftest.py applies to core/api/tests
# ---------------------------------------------------------------------------


def test_python_dotenv_disabled_is_set_for_core_tests() -> None:
    """The root conftest.py sets PYTHON_DOTENV_DISABLED before any import that could
    call python-dotenv's load_dotenv().  Verify it reaches core tests."""
    assert os.environ.get("PYTHON_DOTENV_DISABLED") == "1", (
        "PYTHON_DOTENV_DISABLED must be '1'; the root conftest.py should set it "
        "before tests run to prevent a developer's .env from leaking into tests"
    )
