import json

import pytest

from desktop.services.reference_document import (
    MAX_REFERENCE_BYTES,
    import_reference_document,
    load_reference_document,
)


def test_reference_is_copied_and_has_portable_integrity_manifest(tmp_path):
    source = tmp_path / "approved wires.csv"
    source.write_text("expected_label,description\nW101,Supply\nW102,Control\n", encoding="utf-8")
    workspace = tmp_path / "inspection-1"

    saved, metadata = import_reference_document(source, workspace)

    assert saved.parent == workspace / "references"
    assert saved.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")
    assert metadata["original_filename"] == "approved wires.csv"
    assert metadata["stored_filename"] == saved.name
    assert metadata["label_count"] == 2
    assert len(metadata["sha256"]) == 64
    assert str(tmp_path) not in json.dumps(metadata)
    loaded_path, loaded_metadata = load_reference_document(workspace)
    assert loaded_path == saved
    assert loaded_metadata == metadata


def test_reference_import_rejects_missing_empty_unsupported_and_invalid_files(tmp_path):
    workspace = tmp_path / "inspection"
    with pytest.raises(ValueError, match="does not exist"):
        import_reference_document(tmp_path / "missing.csv", workspace)

    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        import_reference_document(empty, workspace)

    unsupported = tmp_path / "reference.xls"
    unsupported.write_text("data", encoding="utf-8")
    with pytest.raises(ValueError, match="CSV or XLSX"):
        import_reference_document(unsupported, workspace)

    invalid = tmp_path / "invalid.csv"
    invalid.write_text("wrong_header\nW101\n", encoding="utf-8")
    with pytest.raises(ValueError, match="needs a column"):
        import_reference_document(invalid, workspace)


def test_reference_import_enforces_size_limit(tmp_path, monkeypatch):
    source = tmp_path / "reference.csv"
    source.write_text("expected_label\nW101\n", encoding="utf-8")
    monkeypatch.setattr("desktop.services.reference_document.MAX_REFERENCE_BYTES", 2)
    with pytest.raises(ValueError, match="20 MB or smaller"):
        import_reference_document(source, tmp_path / "inspection")


def test_reference_loader_detects_missing_or_modified_copy(tmp_path):
    source = tmp_path / "reference.csv"
    source.write_text("expected_label\nW101\n", encoding="utf-8")
    workspace = tmp_path / "inspection"
    saved, _ = import_reference_document(source, workspace)

    saved.write_text("expected_label\nW999\n", encoding="utf-8")
    with pytest.raises(ValueError, match="has changed"):
        load_reference_document(workspace)


def test_reference_manifest_rejects_path_traversal(tmp_path):
    references = tmp_path / "inspection" / "references"
    references.mkdir(parents=True)
    (references / "reference_document.json").write_text(json.dumps({
        "schema_version": 1,
        "stored_filename": "../outside.csv",
        "sha256": "0" * 64,
        "label_count": 1,
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid filename"):
        load_reference_document(tmp_path / "inspection")


def test_reference_loader_returns_none_for_legacy_inspection(tmp_path):
    assert load_reference_document(tmp_path / "legacy-inspection") is None

def test_reference_import_rejects_corrupt_xlsx(tmp_path):
    source = tmp_path / "corrupt.xlsx"
    source.write_bytes(b"not a zip workbook")
    with pytest.raises(ValueError, match="Could not read the XLSX"):
        import_reference_document(source, tmp_path / "inspection")
