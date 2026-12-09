import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from shipyard_contracts.export import bundle, find_drift, render, write


class Sample(BaseModel):
    amount: Decimal
    note: str | None = None


def sample_with_extra_field() -> type[BaseModel]:
    """Sample as it would look after someone added a field to it."""

    class Sample(BaseModel):
        amount: Decimal
        note: str | None = None
        extra: int

    return Sample


def fake_ts(schema: dict[str, Any]) -> str:
    """Stands in for json2ts so these tests do not need Node."""
    return json.dumps(sorted(schema["$defs"])) + "\n"


def test_render_exports_both_modes() -> None:
    files = render([Sample], fake_ts)
    assert sorted(files) == [
        "schema/Sample.serialization.json",
        "schema/Sample.validation.json",
        "ts/input.ts",
        "ts/output.ts",
    ]
    assert (
        files["schema/Sample.validation.json"]
        != (files["schema/Sample.serialization.json"])
    )
    assert all(text.endswith("\n") for text in files.values())


def test_bundle_roots_at_every_model_without_field_titles() -> None:
    schema = bundle([Sample], "validation")
    assert schema["anyOf"] == [{"$ref": "#/$defs/Sample"}]
    props = schema["$defs"]["Sample"]["properties"]
    assert all("title" not in prop for prop in props.values())


def test_written_output_has_no_drift(tmp_path: Path) -> None:
    expected = render([Sample], fake_ts)
    write(expected, tmp_path)
    assert find_drift(expected, tmp_path) == []


def test_drift_reports_missing_stale_and_changed(tmp_path: Path) -> None:
    expected = render([Sample], fake_ts)
    write(expected, tmp_path)
    (tmp_path / "schema/Sample.validation.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "ts/input.ts").unlink()
    (tmp_path / "schema/Old.validation.json").write_text("{}\n", encoding="utf-8")
    assert find_drift(expected, tmp_path) == [
        "missing: ts/input.ts",
        "stale:   schema/Old.validation.json",
        "changed: schema/Sample.validation.json",
    ]


def test_adding_a_field_drifts_until_regenerated(tmp_path: Path) -> None:
    write(render([Sample], fake_ts), tmp_path)

    changed = render([sample_with_extra_field()], fake_ts)
    assert find_drift(changed, tmp_path) == [
        "changed: schema/Sample.serialization.json",
        "changed: schema/Sample.validation.json",
    ]
    write(changed, tmp_path)
    assert find_drift(changed, tmp_path) == []


def test_write_removes_stale_files(tmp_path: Path) -> None:
    (tmp_path / "ts").mkdir()
    (tmp_path / "ts/old.ts").write_text("x\n", encoding="utf-8")
    write(render([Sample], fake_ts), tmp_path)
    assert not (tmp_path / "ts/old.ts").exists()
