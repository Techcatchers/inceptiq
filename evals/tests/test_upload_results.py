"""The BigQuery upload, offline: the client is faked where the facade builds it."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from evals import upload_results
from evals.upload_results import ResultRow

ROW = ResultRow(
    run_id="ev_1", eval="_smoke", case_id="smoke-1", metric="smoke_replied", value=1.0,
    dataset_version="0123456789ab", git_sha="0123abc",
)  # fmt: skip
ARGS = ["--dataset", "iq_evals", "--table", "results", "--project", "test-proj"]


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []

    class FakeClient:
        def __init__(self, project: str) -> None:
            assert project == "test-proj"

        def load_table_from_json(
            self, rows: object, table: str, **kwargs: object
        ) -> object:
            calls.append({"rows": rows, "table": table, **kwargs})
            return SimpleNamespace(result=lambda: None)

    monkeypatch.setattr(upload_results.bigquery, "Client", FakeClient)
    return calls


def test_loads_rows_into_the_table(
    loads: list[dict[str, object]], tmp_path: Path
) -> None:
    path = tmp_path / "ev_1.jsonl"
    path.write_text(ROW.model_dump_json() + "\n", encoding="utf-8")
    assert upload_results.main([*ARGS, str(path)]) == 0
    [load] = loads
    assert load["table"] == "test-proj.iq_evals.results"
    assert load["rows"] == [ROW.model_dump(mode="json")]
    assert (
        load["job_id"] == "iq_evals_ev_1"
    )  # the same run twice is a BigQuery conflict
    config = load["job_config"]
    assert isinstance(config, upload_results.bigquery.LoadJobConfig)
    assert config.create_disposition == "CREATE_IF_NEEDED"
    assert [f.name for f in config.schema or []] == list(ResultRow.model_fields)


def test_a_bad_row_uploads_nothing(
    loads: list[dict[str, object]], tmp_path: Path
) -> None:
    good, bad = tmp_path / "ev_1.jsonl", tmp_path / "ev_2.jsonl"
    good.write_text(ROW.model_dump_json() + "\n", encoding="utf-8")
    bad.write_text('{"run_id": "ev_2"}\n', encoding="utf-8")
    with pytest.raises(ValidationError):
        upload_results.main([*ARGS, str(good), str(bad)])
    assert loads == []


def test_no_project_fails(
    monkeypatch: pytest.MonkeyPatch, loads: list[dict[str, object]]
) -> None:
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    with pytest.raises(SystemExit):
        upload_results.main(["--dataset", "iq_evals", "--table", "results"])
    assert loads == []
