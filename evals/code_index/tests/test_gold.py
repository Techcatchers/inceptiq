"""Diff hunk → enclosing function mapping (the E4 gold)."""

from evals.code_index.gold import (
    Hunk,
    function_spans,
    is_test,
    parse_hunks,
    touched_functions,
)

SOURCE = """import x


class Invoice:
    @property
    def total(self):
        a = 1
        return a

    def credit(self):
        def inner():
            return 2

        return inner()


def top():
    return 3
"""

DIFF = """diff --git a/m.py b/m.py
--- a/m.py
+++ b/m.py
@@ -7 +7 @@ class Invoice:
-        a = 1
+        a = 2
@@ -8,0 +9,1 @@ class Invoice:
+        a += 1
@@ -14,0 +15,3 @@ class Invoice:
+
+def added():
+    pass
diff --git a/new.py b/new.py
--- /dev/null
+++ b/new.py
@@ -0,0 +1 @@
+x = 1
"""


def test_parse_hunks_reads_old_side_and_skips_new_files() -> None:
    hunks = parse_hunks(DIFF)
    assert list(hunks) == ["m.py"]
    assert hunks["m.py"] == [Hunk(7, 1, 8), Hunk(8, 0, 8), Hunk(14, 0, 0)]


def test_spans_include_decorators_and_nested_defs() -> None:
    spans = {s.qualname: (s.start, s.end) for s in function_spans(SOURCE)}
    assert spans == {
        "Invoice.total": (5, 8),
        "Invoice.credit": (10, 14),
        "Invoice.credit.inner": (11, 12),
        "top": (17, 18),
    }


def test_touched_functions() -> None:
    hunks = parse_hunks(DIFF)["m.py"]
    # an edit in a body, an append to the end of a body; a new top-level def after a
    # body (indent 0) touches nothing
    assert [f.qualname for f in touched_functions(SOURCE, hunks)] == ["Invoice.total"]


def test_innermost_function_wins() -> None:
    got = touched_functions(SOURCE, [Hunk(12, 1, None)])
    assert [f.qualname for f in got] == ["Invoice.credit.inner"]


def test_module_level_change_touches_no_function() -> None:
    assert touched_functions(SOURCE, [Hunk(1, 1, None)]) == []


def test_is_test() -> None:
    assert is_test("erpnext/controllers/tests/test_sales_team.py")
    assert is_test("erpnext/accounts/doctype/sales_invoice/test_sales_invoice.py")
    assert not is_test("erpnext/accounts/doctype/sales_invoice/sales_invoice.py")
    assert not is_test("erpnext/latest_test_data.py")
