from pathlib import Path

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
