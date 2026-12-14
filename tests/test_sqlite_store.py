from pathlib import Path

import pytest

from desktop.services import sqlite_store


def test_inspection_and_photo_records_are_persisted(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    photo = folder / "panel.jpg"
    photo.write_bytes(b"test-image")

    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")
    sqlite_store.add_inspection_photo("inspection-demo", str(photo))

    rows = sqlite_store.list_inspections()
    assert len(rows) == 1
    assert rows[0]["title"] == "Panel A"
    assert rows[0]["photo_count"] == 1
    assert rows[0]["status"] == "IN_PROGRESS"


def test_initialize_database_is_repeatable(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    sqlite_store.initialize_database()
    sqlite_store.initialize_database()

    assert db_file.exists()
    assert sqlite_store.list_inspections() == []



def test_update_inspection_title_persists_trimmed_name_and_timestamp(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Old name")
    original_updated_at = sqlite_store.list_inspections()[0]["updated_at"]

    sqlite_store.update_inspection_title("inspection-demo", "  Main MCC Panel  ")

    row = sqlite_store.list_inspections()[0]
    assert row["title"] == "Main MCC Panel"
    assert row["updated_at"] >= original_updated_at


def test_update_inspection_title_rejects_blank_and_overlong_names(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")

    with pytest.raises(ValueError, match="cannot be empty"):
        sqlite_store.update_inspection_title("inspection-demo", "   ")
    with pytest.raises(ValueError, match="120 characters"):
        sqlite_store.update_inspection_title("inspection-demo", "x" * 121)
    with pytest.raises(ValueError, match="no longer exists"):
        sqlite_store.update_inspection_title("missing", "Panel B")



def test_list_inspection_photos_returns_imported_metadata_in_order(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    first = folder / "first.jpg"
    second = folder / "second.jpg"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")
    sqlite_store.add_inspection_photo("inspection-demo", str(first))
    sqlite_store.add_inspection_photo("inspection-demo", str(second))

    photos = sqlite_store.list_inspection_photos("inspection-demo")
    assert [photo["filename"] for photo in photos] == ["first.jpg", "second.jpg"]
    assert all(photo["original_path"] for photo in photos)
