from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel
from shipyard_contracts.export import find_drift, render, write


class Sample(BaseModel):
    amount: Decimal
    note: str | None = None


def test_render_exports_both_modes() -> None:
    files = render([Sample])
    assert sorted(files) == ["Sample.serialization.json", "Sample.validation.json"]
    assert files["Sample.validation.json"] != files["Sample.serialization.json"]
    assert all(text.endswith("\n") for text in files.values())


def test_written_output_has_no_drift(tmp_path: Path) -> None:
    expected = render([Sample])
    write(expected, tmp_path)
    assert find_drift(expected, tmp_path) == []


def test_drift_reports_missing_stale_and_changed(tmp_path: Path) -> None:
    expected = render([Sample])
    write(expected, tmp_path)
    (tmp_path / "Sample.validation.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "Sample.serialization.json").unlink()
    (tmp_path / "Old.validation.json").write_text("{}\n", encoding="utf-8")
    assert find_drift(expected, tmp_path) == [
        "missing: Sample.serialization.json",
        "stale:   Old.validation.json",
        "changed: Sample.validation.json",
    ]
