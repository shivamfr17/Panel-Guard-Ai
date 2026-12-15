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



def test_database_migration_preserves_legacy_inspections_and_sets_version(tmp_path, monkeypatch):
    import sqlite3

    db_file = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db_file) as connection:
        connection.executescript(
            """
            CREATE TABLE inspections (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, folder_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE inspection_photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inspection_id TEXT NOT NULL, original_path TEXT NOT NULL UNIQUE,
                filename TEXT NOT NULL, imported_at TEXT NOT NULL,
                FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
            );
            INSERT INTO inspections VALUES (
                'legacy-1', 'Old panel', '/legacy/panel', 'IN_PROGRESS',
                '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'
            );
            """
        )

    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()

    assert sqlite_store.get_schema_version() == sqlite_store.CURRENT_SCHEMA_VERSION
    row = sqlite_store.list_inspections()[0]
    assert row["id"] == "legacy-1"
    assert row["title"] == "Old panel"

    with sqlite3.connect(db_file) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(qc_finding_reviews)")
        }
    assert {"finding_fingerprint", "status", "reviewer", "note", "reviewed_at"} <= columns

    with sqlite3.connect(db_file) as connection:
        vision_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(vision_observation_reviews)")
        }
    assert {"observation_fingerprint", "status", "reviewer", "note", "reviewed_at"} <= vision_columns


def test_initialize_database_rejects_a_newer_unknown_schema(tmp_path, monkeypatch):
    import sqlite3

    db_file = tmp_path / "future.sqlite3"
    with sqlite3.connect(db_file) as connection:
        connection.execute("PRAGMA user_version = 999")
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)

    with pytest.raises(RuntimeError, match="newer than this app supports"):
        sqlite_store.initialize_database()


def test_qc_finding_review_is_saved_updated_and_retrieved(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")

    first = sqlite_store.save_qc_finding_review(
        "inspection-demo", "panel.jpg", "QC-0001", "a" * 64,
        reviewer="Shivam", note="Checked against the original photo.",
    )
    assert first["status"] == "REVIEWED"
    assert first["reviewed_at"]
    assert first["reviewer"] == "Shivam"

    reopened = sqlite_store.save_qc_finding_review(
        "inspection-demo", "panel.jpg", "QC-0001", "a" * 64,
        status="OPEN", reviewer="Shivam", note="Needs another look.",
    )
    assert reopened["status"] == "OPEN"
    assert reopened["reviewed_at"] is None
    assert reopened["note"] == "Needs another look."

    other_photo = sqlite_store.save_qc_finding_review(
        "inspection-demo", "panel-2.jpg", "QC-0001", "b" * 64,
        status="OPEN",
    )
    assert other_photo["photo_filename"] == "panel-2.jpg"

    rows = sqlite_store.list_qc_finding_reviews("inspection-demo", "panel.jpg")
    assert len(rows) == 1
    assert rows[0]["status"] == "OPEN"
    assert sqlite_store.list_qc_finding_reviews("inspection-demo") == sorted(
        sqlite_store.list_qc_finding_reviews("inspection-demo"),
        key=lambda row: (row["photo_filename"], row["finding_id"]),
    )


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"status": "DONE"}, "status must be OPEN or REVIEWED"),
        ({"reviewer": "x" * 101}, "Reviewer name"),
        ({"note": "x" * 2001}, "2,000 characters"),
        ({"finding_fingerprint": "bad"}, "SHA-256"),
    ],
)
def test_qc_finding_review_rejects_invalid_values(tmp_path, monkeypatch, kwargs, message):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")

    args = {"finding_fingerprint": "c" * 64, "status": "REVIEWED"}
    args.update(kwargs)
    with pytest.raises(ValueError, match=message):
        sqlite_store.save_qc_finding_review(
            "inspection-demo", "panel.jpg", "QC-0001", **args
        )



def test_vision_observation_review_is_saved_updated_and_retrieved(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")

    first = sqlite_store.save_vision_observation_review(
        "inspection-demo", "panel.jpg", "VLM-1234", "a" * 64,
        reviewer="Shivam", note="Visible marker confirmed on the original photo.",
    )
    assert first["status"] == "CONFIRMED"
    assert first["reviewed_at"]
    assert first["reviewer"] == "Shivam"

    dismissed = sqlite_store.save_vision_observation_review(
        "inspection-demo", "panel.jpg", "VLM-1234", "a" * 64,
        status="DISMISSED", reviewer="Shivam", note="The proposed detail is not supported.",
    )
    assert dismissed["status"] == "DISMISSED"
    assert dismissed["reviewed_at"]

    reopened = sqlite_store.save_vision_observation_review(
        "inspection-demo", "panel.jpg", "VLM-1234", "a" * 64,
        status="OPEN", reviewer="Shivam", note="Needs another look.",
    )
    assert reopened["status"] == "OPEN"
    assert reopened["reviewed_at"] is None

    other_photo = sqlite_store.save_vision_observation_review(
        "inspection-demo", "panel-2.jpg", "VLM-1234", "b" * 64, status="OPEN",
    )
    assert other_photo["photo_filename"] == "panel-2.jpg"
    rows = sqlite_store.list_vision_observation_reviews("inspection-demo", "panel.jpg")
    assert len(rows) == 1
    assert rows[0]["status"] == "OPEN"
    assert len(sqlite_store.list_vision_observation_reviews("inspection-demo")) == 2


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"status": "REVIEWED"}, "status must be OPEN, CONFIRMED or DISMISSED"),
        ({"reviewer": "x" * 101}, "Reviewer name"),
        ({"note": "x" * 2001}, "2,000 characters"),
        ({"observation_fingerprint": "bad"}, "SHA-256"),
    ],
)
def test_vision_observation_review_rejects_invalid_values(tmp_path, monkeypatch, kwargs, message):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")

    args = {"observation_fingerprint": "c" * 64, "status": "CONFIRMED"}
    args.update(kwargs)
    with pytest.raises(ValueError, match=message):
        sqlite_store.save_vision_observation_review(
            "inspection-demo", "panel.jpg", "VLM-0001", **args
        )
