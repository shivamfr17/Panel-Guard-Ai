import json
import sqlite3
import stat
import zipfile
from pathlib import Path

import pytest

from desktop.services import backup_restore


def _make_database(path: Path, *, with_data: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            CREATE TABLE inspections (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, folder_path TEXT NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE inspection_photos (
                id INTEGER PRIMARY KEY, inspection_id TEXT NOT NULL,
                original_path TEXT NOT NULL UNIQUE, filename TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                FOREIGN KEY (inspection_id) REFERENCES inspections(id)
            );
            """
        )
        connection.execute("PRAGMA user_version = 3")
        if with_data:
            connection.execute(
                "INSERT INTO inspections VALUES (?, ?, ?, ?, ?, ?)",
                ("inspection-1", "Panel A", "inspections/inspection-1",
                 "IN_PROGRESS", "2026-12-15T10:00:00+00:00", "2026-12-15T10:00:00+00:00"),
            )
        connection.commit()
    finally:
        connection.close()


def _source_profile(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    app_root = tmp_path / "source-profile"
    inspections = app_root / "inspections"
    inspections.mkdir(parents=True)
    database = app_root / "panel_guard.sqlite3"
    _make_database(database, with_data=True)
    photo = inspections / "inspection-1" / "originals" / "panel.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"original photo bytes")
    report = inspections / "inspection-1" / "results" / "report.json"
    report.parent.mkdir(parents=True)
    report.write_text('{"status":"saved"}', encoding="utf-8")
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "INSERT INTO inspection_photos "
            "(inspection_id, original_path, filename, imported_at) VALUES (?, ?, ?, ?)",
            ("inspection-1", str(photo), photo.name, "2026-12-15T10:00:00+00:00"),
        )
        connection.commit()
    finally:
        connection.close()
    monkeypatch.setattr(backup_restore, "database_path", lambda: database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: inspections)
    return database, inspections


def test_backup_contains_consistent_database_and_inspection_files(tmp_path, monkeypatch):
    _database, inspections = _source_profile(tmp_path, monkeypatch)
    destination = tmp_path / "backups" / "panel-guard.zip"

    result = backup_restore.create_backup(destination)

    assert result == destination
    assert destination.is_file()
    with zipfile.ZipFile(destination) as archive:
        names = set(archive.namelist())
        assert "manifest.json" in names
        assert "database/panel_guard.sqlite3" in names
        assert "inspections/inspection-1/originals/panel.jpg" in names
        assert "inspections/inspection-1/results/report.json" in names
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == backup_restore.BACKUP_FORMAT
        assert manifest["file_count"] == len(names) - 1
        assert all(len(item["sha256"]) == 64 for item in manifest["files"])
    assert inspections.is_dir()


def test_backup_refuses_to_overwrite_existing_destination(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    destination = tmp_path / "backup.zip"
    destination.write_bytes(b"keep me")

    with pytest.raises(FileExistsError):
        backup_restore.create_backup(destination)

    assert destination.read_bytes() == b"keep me"


def test_restore_round_trip_into_empty_profile(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    backup_path = backup_restore.create_backup(tmp_path / "backup.zip")

    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    result = backup_restore.restore_backup(backup_path)

    connection = sqlite3.connect(target_database)
    try:
        row = connection.execute(
            "SELECT id, title, folder_path FROM inspections WHERE id = 'inspection-1'"
        ).fetchone()
        photo_row = connection.execute(
            "SELECT original_path, filename FROM inspection_photos WHERE inspection_id = 'inspection-1'"
        ).fetchone()
    finally:
        connection.close()
    assert row == (
        "inspection-1", "Panel A", str(target_inspections / "inspection-1")
    )
    assert photo_row == (
        str(target_inspections / "inspection-1" / "originals" / "panel.jpg"),
        "panel.jpg",
    )
    assert (target_inspections / "inspection-1" / "originals" / "panel.jpg").read_bytes() == b"original photo bytes"
    assert (target_inspections / "inspection-1" / "results" / "report.json").is_file()
    assert result["restored_file_count"] == 3
    assert result["database_schema_version"] == 3


def test_restore_rejects_existing_inspection_data_without_modifying_it(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    backup_path = backup_restore.create_backup(tmp_path / "backup.zip")

    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    existing = target_inspections / "keep.txt"
    existing.write_text("existing user data", encoding="utf-8")
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    with pytest.raises(ValueError, match="not empty"):
        backup_restore.restore_backup(backup_path)

    assert existing.read_text(encoding="utf-8") == "existing user data"


def test_restore_rejects_archive_path_traversal(tmp_path, monkeypatch):
    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("inspections/../outside.txt", b"no")
        archive.writestr("manifest.json", b"{}")

    with pytest.raises(ValueError, match="unsafe file path"):
        backup_restore.restore_backup(archive_path)


def test_restore_rejects_checksum_mismatch_before_writing_files(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    backup_path = backup_restore.create_backup(tmp_path / "backup.zip")
    tampered = tmp_path / "tampered.zip"

    with zipfile.ZipFile(backup_path, "r") as source:
        entries = [(item.filename, source.read(item)) for item in source.infolist()]
    entries = [
        (name, (b"!" + data[1:]) if name.endswith("panel.jpg") and data else data)
        for name, data in entries
    ]
    with zipfile.ZipFile(tampered, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for name, data in entries:
            target.writestr(name, data)

    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    with pytest.raises(ValueError, match="checksum or size"):
        backup_restore.restore_backup(tampered)

    assert not (target_inspections / "inspection-1").exists()


def test_restore_rejects_symlink_entries(tmp_path, monkeypatch):
    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    archive_path = tmp_path / "symlink.zip"
    link = zipfile.ZipInfo("inspections/link")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(link, b"target")
        archive.writestr("manifest.json", b"{}")

    with pytest.raises(ValueError, match="symbolic link"):
        backup_restore.restore_backup(archive_path)


def test_restore_rejects_newer_database_schema(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    backup_path = backup_restore.create_backup(tmp_path / "backup.zip")

    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    # Change the supported version for this test without altering the backup.
    monkeypatch.setattr(backup_restore, "CURRENT_SCHEMA_VERSION", 2)
    with pytest.raises(ValueError, match="newer than this app supports"):
        backup_restore.restore_backup(backup_path)

    assert target_database.is_file()


@pytest.mark.parametrize(
    "member_name",
    [
        "inspections/inspection-1/photo:stream.jpg",
        "inspections/CON",
        "inspections/folder/NUL.txt",
        "inspections/trailing-dot.",
        "inspections/trailing-space ",
        "inspections/control-\x01.txt",
    ],
)
def test_backup_rejects_nonportable_windows_paths(member_name):
    with pytest.raises(ValueError, match="not portable to Windows"):
        backup_restore._relative_member_name(member_name)


def test_restore_refuses_unknown_database_tables_with_existing_rows(tmp_path, monkeypatch):
    _source_profile(tmp_path, monkeypatch)
    backup_path = backup_restore.create_backup(tmp_path / "backup.zip")

    target_root = tmp_path / "target-profile"
    target_inspections = target_root / "inspections"
    target_inspections.mkdir(parents=True)
    target_database = target_root / "panel_guard.sqlite3"
    _make_database(target_database)
    connection = sqlite3.connect(target_database)
    try:
        connection.execute("CREATE TABLE custom_user_notes (note TEXT NOT NULL)")
        connection.execute("INSERT INTO custom_user_notes VALUES ('keep this record')")
        connection.commit()
    finally:
        connection.close()
    monkeypatch.setattr(backup_restore, "database_path", lambda: target_database)
    monkeypatch.setattr(backup_restore, "inspection_root", lambda: target_inspections)

    with pytest.raises(ValueError, match="will not overwrite existing inspection data"):
        backup_restore.restore_backup(backup_path)

    connection = sqlite3.connect(target_database)
    try:
        row = connection.execute("SELECT note FROM custom_user_notes").fetchone()
    finally:
        connection.close()
    assert row == ("keep this record",)


def test_empty_profile_rejects_orphaned_sqlite_sidecars(tmp_path):
    database = tmp_path / "panel_guard.sqlite3"
    Path(str(database) + "-wal").write_bytes(b"stale wal")
    assert not backup_restore._is_empty_existing_database(database)
