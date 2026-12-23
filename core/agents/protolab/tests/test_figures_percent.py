"""Check 8's refusals say what to fix (24 Nov, run ``ev_98e91b6d``): ``pricing-rule``'s
frame holds today's ``discount_percentage = 3`` as the param 3, and both runs wrote
"3%" in a today line, were told "3 isn't a param" (it is), and wrote it again: the
case was lost. The rule stands (3% is the fraction 0.03, which no param holds); the
refusal now names the percent. "Rounded half up" is told to use the mode's code."""

from core.agents.protolab.accept import refused_in
from core.agents.protolab.figures import Sources, allowed_from, figures_problems

REQUEST = "Wholesale customers get 5% off order lines of 100 units or more."
PARAMS = (50, 3, 100, 100, 0.05)
"""The stored frame's params: today's 50 and 3 (cited), the divisor, the new 100 and
5% from the request."""
ALLOWED = allowed_from(PARAMS, Sources(request=REQUEST))


def test_a_param_written_as_a_percent_is_refused_saying_so() -> None:
    line = "Today a 3% discount applies to order lines of 50 units or more."
    (problem,) = figures_problems("line 3", line, ALLOWED)
    assert problem.startswith("line 3: 3 alone may be stated, but 3% or 3 percent")
    assert "reads as the fraction 0.03" in problem
    assert "isn't a param" not in problem  # the old text no retry could act on
    (worded,) = figures_problems("line 3", "a discount of 3 percent", ALLOWED)
    assert worded == problem


def test_what_the_retry_is_told_to_write_passes() -> None:
    fixed = "Today a discount percentage of 3 applies to lines of 50 units or more."
    assert figures_problems("line 3", fixed, ALLOWED) == []
    assert (
        figures_problems("line 1", "Applies 5% off to 100 units or more.", ALLOWED)
        == []
    )


def test_a_figure_from_nowhere_keeps_its_refusal() -> None:
    (problem,) = figures_problems("line 2", "Pays 7% on every line.", ALLOWED)
    assert problem.startswith(
        "line 2: 7 isn't a param, in the request or in a decision"
    )


def test_half_is_told_to_name_the_mode_by_its_code() -> None:
    (problem,) = figures_problems("line 7", "Rounded half up to the cent.", ALLOWED)
    assert "name a rounding mode by its code" in problem
    assert figures_problems("line 7", "Rounded half_up to the cent.", ALLOWED) == []


def test_the_last_reply_drops_the_line_the_first_reply_was_told_about() -> None:
    """0.6.3's last-reply rule composes with the message: the first reply hears the
    percent's own refusal, and a last reply that still writes it loses that line
    (``accept.lines_dropped`` reads the same ``refused``), never the run."""
    line = "Today a 3% discount applies to order lines of 50 units or more."
    assert refused_in(line, ALLOWED) == "3"
    assert refused_in("Today a discount percentage of 3 applies.", ALLOWED) == ""
