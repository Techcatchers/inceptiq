"""The table index and read's pure parts (ADR 0013 §6 to §8): the personal-data marks,
what a marked column keeps from a model, a table export's check, ``check_query``, the
frame's ranking and the failure codes. No database, no network."""

from datetime import UTC, datetime

import pytest
from pydantic import JsonValue

from core.db.rows import Mark
from core.integrations import sensitive, sync_status, table_read, table_sync
from core.integrations.netguard import AddressRefused, Refusal
from core.integrations.table_sync import StoredTable
from inceptiq_sdk import (
    AuthError,
    Batch,
    ConnectRefused,
    DatabaseError,
    Node,
    PluginContractError,
    Provenance,
    QueryRefused,
)
from inceptiq_sdk.tables import (
    Column,
    ColumnType,
    RowQuery,
    TableAttrs,
)

INV, CUS, REP = "s.invoice", "s.customer", "s.sales_person"
SEEN = Provenance(
    source_system="db",
    source_ref=INV,
    source_version="v",
    observed_at=datetime(2026, 11, 15, tzinfo=UTC),
)


def column(name: str, kind: ColumnType = ColumnType.STR, **extra: object) -> Column:
    return Column.model_validate(
        {"name": name, "type": kind, "db_type": "T", "nullable": True} | extra
    )


def attrs(name: str, columns: list[Column], **extra: object) -> TableAttrs:
    schema, _, table = name.partition(".")
    raw: dict[str, object] = {
        "schema": schema,
        "name": table,
        "view": False,
        "rows_estimate": 3,
        "primary_key": ["name"],
        "columns": [c.model_dump() for c in columns],
    }
    return TableAttrs.model_validate(raw | extra)


CUSTOMER = attrs(
    CUS,
    [column("name"), column("email"), column("region", values=["north", "south"])],
    sample=[{"name": "C-1", "email": "a@x.example", "region": "north"}],
)
INVOICE = attrs(
    INV,
    [
        column("name"),
        column("buyer_email", references={"table": CUS, "column": "email"}),
        column("customer", references={"table": CUS, "column": "name"}),
        column("status", values=["paid", "unpaid"]),
        column("total", ColumnType.DECIMAL),
        column("posted", ColumnType.DATE),
        column("photo", ColumnType.OTHER),
    ],
)


@pytest.mark.parametrize(
    ("table", "name", "marked"),
    [
        (CUS, "email", True),
        (CUS, "customerEmail", True),
        (CUS, "mobile_no", True),
        (CUS, "tax_id", True),
        (CUS, "first_name", True),
        (REP, "name", True),  # a bare name in a person-like table
        (CUS, "name", False),
        (INV, "sales_person_name", True),
        (INV, "status", False),
        (INV, "ship_date", False),
        (INV, "zip", True),
    ],
)
def test_names_suggest_personal_data(table: str, name: str, marked: bool) -> None:
    assert sensitive.by_name(table, name) is marked


def test_a_key_into_a_marked_column_is_suggested_and_an_admin_wins() -> None:
    marks = {(CUS, "name"): True}
    final = sensitive.sensitive(INV, INVOICE.columns, marks)
    assert final["buyer_email"]  # by name
    assert final["customer"]  # by its key into a marked column
    assert not final["status"]
    unmarked = sensitive.sensitive(INV, INVOICE.columns, {(INV, "buyer_email"): False})
    assert not unmarked["buyer_email"]


def test_a_stored_table_keeps_its_sample_and_drops_marked_code_lists() -> None:
    stored = table_sync.apply_marks(CUS, CUSTOMER, [])
    assert stored.marked == ["email"]
    assert stored.suggested == ["email"]
    assert stored.sample == CUSTOMER.sample  # as read: admins only see it
    overridden = table_sync.apply_marks(
        CUS, CUSTOMER, [Mark(table=CUS, column="region", sensitive=True)]
    )
    region = next(c for c in overridden.columns if c.name == "region")
    assert (region.values, region.type) == (None, ColumnType.STR)  # name, type kept
    assert overridden.marked == ["email", "region"]
    assert overridden.suggested == ["email"]


def test_a_key_is_never_suggested_but_an_admin_may_mark_it() -> None:
    person = attrs(REP, [column("name"), column("email")])
    stored = table_sync.apply_marks(REP, person, [])
    assert stored.marked == ["email"]  # "name" is a person's, but it's the key
    team = attrs(
        "s.team",
        [column("name"), column("rep", references={"table": REP, "column": "name"})],
    )
    assert table_sync.apply_marks("s.team", team, []).marked == []
    marked = [Mark(table=REP, column="name", sensitive=True)]
    assert table_sync.apply_marks("s.team", team, marked).marked == ["rep"]


def test_an_export_holds_the_one_table_asked_for() -> None:
    node = Node(
        kind="table",
        ref=CUS,
        name="customer",
        attrs=CUSTOMER.model_dump(mode="json", by_alias=True),
        provenance=SEEN,
    )
    assert table_sync.checked(Batch(nodes=[node]), CUS) == CUSTOMER
    for batch, ref in ((Batch(nodes=[node, node]), CUS), (Batch(nodes=[node]), INV)):
        with pytest.raises(PluginContractError):
            table_sync.checked(batch, ref)


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (QueryRefused("schema_changed"), "not_found"),
        (ConnectRefused("auth_refused"), "auth_refused"),
        (AuthError("no"), "auth_refused"),
        (DatabaseError(None, auth=True), "auth_refused"),
        (TimeoutError(), "timeout"),
        (AddressRefused(Refusal.PRIVATE), "unreachable"),
        (DatabaseError("08006"), "unreachable"),
    ],
)
def test_a_failed_table_stores_a_code(exc: Exception, code: str) -> None:
    assert table_sync.error_code(exc) == code
    status = sync_status.failure("table", exc)
    assert status["error_code"] == code
    assert status["error"] == table_sync.REASONS[code]
    assert sync_status.stopped("table", timed_out=True)["error_code"] == "timeout"


def stored() -> dict[str, StoredTable]:
    return {
        CUS: table_sync.apply_marks(CUS, CUSTOMER, []),
        INV: table_sync.apply_marks(INV, INVOICE, []),
    }


def col(table: str, name: str) -> JsonValue:
    return {"table": table, "column": name}


def query(**fields: JsonValue) -> RowQuery:
    raw: dict[str, JsonValue] = {
        "table": INV,
        "columns": [col(INV, "name")],
        "limit": 5,
    }
    return RowQuery.model_validate(raw | fields)


JOIN: JsonValue = [{"column": col(INV, "customer"), "to": col(CUS, "name")}]


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({}, None),
        ({"joins": JOIN, "columns": [col(CUS, "region")]}, None),
        ({"table": "s.gone"}, "s.gone: not in scope"),
        ({"columns": [col(CUS, "region")]}, "isn't in the read"),
        ({"columns": [col(INV, "nope")]}, "no such column"),
        ({"columns": [col(INV, "photo")]}, "can't be read"),
        (
            {"joins": [{"column": col(INV, "status"), "to": col(CUS, "name")}]},
            "no foreign key",
        ),
        (
            {"joins": [{"column": col(INV, "buyer_email"), "to": col(CUS, "email")}]},
            "isn't many-to-one",
        ),
        (
            {"where": [{"column": col(INV, "status"), "op": "eq", "value": "void"}]},
            "codes",
        ),
        (  # a marked column filters like any other
            {
                "joins": JOIN,
                "where": [{"column": col(CUS, "email"), "op": "eq", "value": "x"}],
            },
            None,
        ),
        (
            {"where": [{"column": col(INV, "status"), "op": "in", "value": ["paid"]}]},
            None,
        ),
        (
            {"where": [{"column": col(INV, "total"), "op": "gt", "value": "abc"}]},
            "type",
        ),
        (
            {
                "where": [
                    {"column": col(INV, "posted"), "op": "ge", "value": "2027-01-01"}
                ]
            },
            None,
        ),
    ],
)
def test_check_query(fields: dict[str, JsonValue], problem: str | None) -> None:
    found = table_read.check_query(query(**fields), stored())
    if problem is None:
        assert found == []
    else:
        assert any(problem in p for p in found), found
        assert "void" not in " ".join(found)  # never a value


def test_the_frame_keeps_the_tables_sharing_the_most_words() -> None:
    tables = list(stored().values())
    ranked = table_read._rank(  # pyright: ignore[reportPrivateUsage]
        tables, "the invoice status for each customer", 1
    )
    assert [t.ref for t in ranked] == [INV]


@pytest.mark.parametrize(
    ("exc", "reason"),
    [
        (TimeoutError(), "timeout"),
        (QueryRefused("schema_changed"), "schema_changed"),
        (QueryRefused("invalid_query"), "invalid_query"),
        (ConnectRefused("auth_refused"), "auth_refused"),
        (DatabaseError(None), "unreachable"),
    ],
)
def test_read_failures_have_fixed_reasons(exc: Exception, reason: str) -> None:
    assert table_read.failure(exc) == reason


def test_a_marked_columns_values_never_reach_the_frame() -> None:
    """A code list stored before a mark, or a column marked now: the frame's copy
    carries neither, and no sample."""
    from core.integrations.tests.test_sync_unit import connection  # noqa: PLC0415

    region = [{"table": CUS, "column": "region", "sensitive": True}]
    row = connection(scope={"all": False, "resources": [CUS], "marks": region})
    frame = table_read._current(stored()[CUS], row)  # pyright: ignore[reportPrivateUsage]
    dumped = frame.model_dump_json()
    for value in ("north", "south", "a@x.example"):
        assert value not in dumped
    assert frame.marked == ["email", "region"]
    assert frame.sample == []
    unmarked = [{"table": CUS, "column": "email", "sensitive": False}]
    row = connection(scope={"all": False, "resources": [CUS], "marks": unmarked})
    assert table_read._current(stored()[CUS], row).marked == []  # pyright: ignore[reportPrivateUsage]


def test_a_mark_change_reads_its_table_again() -> None:
    from core.integrations import sync_queue  # noqa: PLC0415 - the queue's one helper
    from core.integrations.tests.test_sync_unit import connection  # noqa: PLC0415

    scope: dict[str, JsonValue] = {"all": False, "resources": ["a/x", "a/y"]}
    before = connection(scope=scope)
    marked = scope | {"marks": [{"table": "a/x", "column": "c", "sensitive": True}]}
    after = connection(scope=marked)
    assert sync_queue.remarked(before, after) == ["a/x"]
    assert sync_queue.remarked(after, after) == []
    elsewhere = scope | {"marks": [{"table": "a/z", "column": "c", "sensitive": True}]}
    assert sync_queue.remarked(before, connection(scope=elsewhere)) == []
