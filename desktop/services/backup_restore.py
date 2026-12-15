from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from desktop.services.image_store import inspection_root
from desktop.services.sqlite_store import CURRENT_SCHEMA_VERSION, database_path


BACKUP_FORMAT = "panel-guard-ai-backup"
BACKUP_SCHEMA_VERSION = 1
MANIFEST_NAME = "manifest.json"
MAX_ARCHIVE_MEMBERS = 50_000
MAX_MEMBER_BYTES = 512 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
_COPY_CHUNK_BYTES = 1024 * 1024


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_COPY_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_member_name(name: str) -> str:
    """Validate a portable ZIP path and return its normalized POSIX form."""
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
        raise ValueError("Backup contains an invalid file path.")
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Backup contains an unsafe file path.")
    if ":" in path.parts[0]:
        raise ValueError("Backup contains a drive-qualified file path.")
    normalized = path.as_posix()
    if normalized != name:
        raise ValueError("Backup contains a non-canonical file path.")
    # Reject Windows drive/alternate-stream characters and reserved device names
    # even when this backup is being restored on a different operating system.
    invalid_windows_chars = set('<>:"|?*')
    reserved_windows_names = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{index}" for index in range(1, 10)),
        *(f"LPT{index}" for index in range(1, 10)),
    }
    for part in path.parts:
        if (
            any(ord(char) < 32 or char in invalid_windows_chars for char in part)
            or part.endswith((" ", "."))
            or part.split(".", 1)[0].upper() in reserved_windows_names
        ):
            raise ValueError("Backup contains a path that is not portable to Windows.")
    if normalized != "database/panel_guard.sqlite3" and not normalized.startswith("inspections/"):
        raise ValueError("Backup contains a file outside the application data folders.")
    return normalized


def _iter_inspection_files(root: Path):
    if not root.exists():
        return
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            candidate = current_path / directory
            if candidate.is_symlink():
                raise ValueError(f"Inspection data contains a symbolic link: {candidate.name}")
        directories.sort()
        for filename in sorted(filenames):
            candidate = current_path / filename
            if candidate.is_symlink() or not candidate.is_file():
                raise ValueError(f"Inspection data contains an unsupported file: {candidate.name}")
            yield candidate


def _sqlite_snapshot(source_path: Path, snapshot_path: Path) -> int:
    if not source_path.is_file():
        raise ValueError("The local inspection database does not exist yet.")
    source = sqlite3.connect(str(source_path), timeout=15)
    target = sqlite3.connect(str(snapshot_path), timeout=15)
    try:
        source.backup(target)
        result = target.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise ValueError("The inspection database failed its integrity check.")
        version = int(target.execute("PRAGMA user_version").fetchone()[0])
        if version > CURRENT_SCHEMA_VERSION:
            raise ValueError(
                f"Database schema {version} is newer than this application supports."
            )
        target.commit()
        return version
    finally:
        target.close()
        source.close()


def create_backup(destination: str | Path) -> Path:
    """Create a consistent, checksummed ZIP backup without overwriting a file."""
    output = Path(destination).expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"A file already exists at {output}. Choose a new backup name.")

    db_path = database_path().resolve()
    inspections_location = inspection_root()
    if inspections_location.is_symlink():
        raise ValueError("The inspections folder is a symbolic link; backup was stopped.")
    inspections = inspections_location.resolve()
    try:
        output.relative_to(inspections)
    except ValueError:
        pass
    else:
        raise ValueError("Save the backup outside the inspections folder.")

    output.parent.mkdir(parents=True, exist_ok=True)
    # Claim the destination exclusively so a concurrent backup cannot be overwritten.
    with output.open("xb"):
        pass

    temporary_archive: Path | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="panel-guard-backup-") as temp_name:
            snapshot = Path(temp_name) / "panel_guard.sqlite3"
            schema_version = _sqlite_snapshot(db_path, snapshot)

            sources: list[tuple[str, Path]] = [
                ("database/panel_guard.sqlite3", snapshot)
            ]
            inspection_snapshot_root = Path(temp_name) / "inspections"
            for file_path in _iter_inspection_files(inspections):
                relative = file_path.relative_to(inspections).as_posix()
                before = file_path.stat()
                snapshot_path = inspection_snapshot_root / relative
                snapshot_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file_path, snapshot_path)
                after = file_path.stat()
                source_identity_before = (
                    before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_ino
                )
                source_identity_after = (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_ino
                )
                if source_identity_before != source_identity_after:
                    raise RuntimeError(
                        f"Inspection file changed while the backup was being created: {relative}. "
                        "Run the backup again after processing has finished."
                    )
                if snapshot_path.stat().st_size != before.st_size:
                    raise RuntimeError(f"Could not snapshot inspection file safely: {relative}")
                sources.append((f"inspections/{relative}", snapshot_path))
            sources.sort(key=lambda pair: pair[0])
            if len(sources) + 1 > MAX_ARCHIVE_MEMBERS:
                raise ValueError("Inspection data contains too many files for one backup.")

            manifest_files: list[dict[str, Any]] = []
            total_size = 0
            for member_name, source_path in sources:
                _relative_member_name(member_name)
                size = source_path.stat().st_size
                if size > MAX_MEMBER_BYTES:
                    raise ValueError(f"File is too large to back up safely: {member_name}")
                total_size += size
                if total_size > MAX_TOTAL_UNCOMPRESSED_BYTES:
                    raise ValueError("Inspection data is larger than the backup size limit.")
                manifest_files.append({
                    "path": member_name,
                    "size": size,
                    "sha256": _sha256_file(source_path),
                })

            manifest = {
                "format": BACKUP_FORMAT,
                "schema_version": BACKUP_SCHEMA_VERSION,
                "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "database_schema_version": schema_version,
                "file_count": len(manifest_files),
                "total_size_bytes": total_size,
                "files": manifest_files,
            }

            fd, temporary_name = tempfile.mkstemp(
                prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
            )
            os.close(fd)
            temporary_archive = Path(temporary_name)
            with zipfile.ZipFile(
                temporary_archive, "w", compression=zipfile.ZIP_DEFLATED,
                compresslevel=6, allowZip64=True,
            ) as archive:
                manifest_bytes = json.dumps(
                    manifest, indent=2, ensure_ascii=False, allow_nan=False
                ).encode("utf-8")
                if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                    raise ValueError("Backup manifest is too large.")
                archive.writestr(MANIFEST_NAME, manifest_bytes)
                for member_name, source_path in sources:
                    archive.write(source_path, arcname=member_name)

        os.replace(temporary_archive, output)
        temporary_archive = None
        return output
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        if temporary_archive is not None:
            temporary_archive.unlink(missing_ok=True)


def _is_empty_existing_database(path: Path) -> bool:
    if not path.exists():
        return not (
            Path(str(path) + "-wal").exists()
            or Path(str(path) + "-shm").exists()
        )
    try:
        connection = sqlite3.connect(str(path), timeout=10)
        try:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            required = {"inspections", "inspection_photos"}
            if not required.issubset(tables):
                return False
            # Do not discard user rows in tables introduced by a newer or custom build.
            for table in tables:
                quoted_table = '"' + table.replace('"', '""') + '"'
                if connection.execute(
                    f"SELECT 1 FROM {quoted_table} LIMIT 1"
                ).fetchone():
                    return False
            checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint and int(checkpoint[0]) != 0:
                return False
        finally:
            connection.close()
        # A sidecar that remains after all connections close could be replayed against
        # the replacement database at the same path. Do not proceed in that state.
        if Path(str(path) + "-wal").exists() or Path(str(path) + "-shm").exists():
            return False
        return True
    except sqlite3.Error:
        return False


def _read_archive_member_bounded(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, maximum_bytes: int
) -> bytes:
    """Read one ZIP entry with an actual decompressed-byte limit."""
    output = bytearray()
    with archive.open(info, "r") as source:
        while True:
            chunk = source.read(min(_COPY_CHUNK_BYTES, maximum_bytes + 1 - len(output)))
            if not chunk:
                break
            output.extend(chunk)
            if len(output) > maximum_bytes:
                raise ValueError("Backup manifest expands beyond the allowed size.")
    return bytes(output)


def _validate_manifest(raw: bytes, members: set[str]) -> dict[str, Any]:
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Backup manifest is not valid UTF-8 JSON.") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Backup manifest has an invalid format.")
    if manifest.get("format") != BACKUP_FORMAT:
        raise ValueError("This file is not a Panel Guard AI backup.")
    if manifest.get("schema_version") != BACKUP_SCHEMA_VERSION:
        raise ValueError("This backup format version is not supported.")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Backup manifest does not contain a file list.")

    if len(files) != len(members):
        raise ValueError("Backup manifest file count does not match archive contents.")
    expected: dict[str, tuple[int, str]] = {}
    expected_casefold: set[str] = set()
    total = 0
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Backup manifest contains an invalid file entry.")
        name = _relative_member_name(item.get("path"))
        if name.casefold() in expected_casefold:
            raise ValueError("Backup manifest contains duplicate file paths.")
        expected_casefold.add(name.casefold())
        size = item.get("size")
        digest = item.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0 or size > MAX_MEMBER_BYTES:
            raise ValueError(f"Backup manifest contains an invalid size for {name}.")
        if (
            not isinstance(digest, str) or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest.lower())
        ):
            raise ValueError(f"Backup manifest contains an invalid checksum for {name}.")
        expected[name] = (size, digest.lower())
        total += size
        if total > MAX_TOTAL_UNCOMPRESSED_BYTES:
            raise ValueError("Backup exceeds the expanded data size limit.")

    if set(expected) != members:
        raise ValueError("Backup manifest and archive contents do not match.")
    if "database/panel_guard.sqlite3" not in expected:
        raise ValueError("Backup does not contain the inspection database.")
    if int(manifest.get("file_count", -1)) != len(expected):
        raise ValueError("Backup manifest file count is inconsistent.")
    if int(manifest.get("total_size_bytes", -1)) != total:
        raise ValueError("Backup manifest total size is inconsistent.")
    return {"manifest": manifest, "expected": expected, "total_size": total}


def _verify_and_stage(archive: zipfile.ZipFile, info_by_name: dict[str, zipfile.ZipInfo],
                      expected: dict[str, tuple[int, str]], stage: Path) -> None:
    for name, (expected_size, expected_digest) in expected.items():
        target = stage / PurePosixPath(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        copied = 0
        try:
            with archive.open(info_by_name[name], "r") as source, target.open("xb") as output:
                while True:
                    chunk = source.read(_COPY_CHUNK_BYTES)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > expected_size or copied > MAX_MEMBER_BYTES:
                        raise ValueError(f"Backup file exceeded its declared size: {name}")
                    digest.update(chunk)
                    output.write(chunk)
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            raise ValueError(f"Could not safely read backup file {name}: {exc}") from exc
        if copied != expected_size or digest.hexdigest() != expected_digest:
            raise ValueError(f"Backup checksum or size verification failed for {name}.")


def _rebase_database_paths(
    database: Path,
    staged_inspections: Path,
    final_inspections: Path,
) -> None:
    """Rewrite absolute source-machine paths so a restored profile opens locally."""
    connection = sqlite3.connect(str(database), timeout=10)
    try:
        rows = connection.execute(
            "SELECT id FROM inspections"
        ).fetchall()
        inspection_ids: set[str] = set()
        for (raw_id,) in rows:
            inspection_id = str(raw_id or "")
            if not inspection_id or "/" in inspection_id or "\\" in inspection_id:
                raise ValueError("Backup database contains an invalid inspection ID.")
            _relative_member_name(f"inspections/{inspection_id}/placeholder")
            if inspection_id.casefold() in inspection_ids:
                raise ValueError("Backup database contains duplicate inspection IDs.")
            inspection_ids.add(inspection_id)
            (staged_inspections / inspection_id).mkdir(parents=True, exist_ok=True)
            connection.execute(
                "UPDATE inspections SET folder_path = ? WHERE id = ?",
                (str(final_inspections / inspection_id), inspection_id),
            )

        photo_rows = connection.execute(
            "SELECT id, inspection_id, filename FROM inspection_photos"
        ).fetchall()
        for photo_id, raw_inspection_id, raw_filename in photo_rows:
            inspection_id = str(raw_inspection_id or "")
            filename = str(raw_filename or "")
            if inspection_id not in inspection_ids or not filename:
                raise ValueError("Backup database contains an invalid photograph record.")
            member = f"inspections/{inspection_id}/originals/{filename}"
            _relative_member_name(member)
            staged_photo = staged_inspections / inspection_id / "originals" / filename
            if not staged_photo.is_file():
                raise ValueError(
                    f"Backup is missing an original photograph recorded by the database: {filename}"
                )
            connection.execute(
                "UPDATE inspection_photos SET original_path = ? WHERE id = ?",
                (str(final_inspections / inspection_id / "originals" / filename), photo_id),
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _validate_database(path: Path) -> int:
    try:
        connection = sqlite3.connect(str(path), timeout=10)
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise ValueError("Backup database failed its integrity check.")
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_key_errors:
                raise ValueError("Backup database contains broken foreign-key records.")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > CURRENT_SCHEMA_VERSION:
                raise ValueError(
                    f"Backup database schema {version} is newer than this app supports."
                )
            return version
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise ValueError(f"Backup database could not be opened: {exc}") from exc


def restore_backup(source: str | Path) -> dict[str, Any]:
    """Restore only into an empty app profile; validate everything before replacing paths."""
    archive_path = Path(source).expanduser()
    if not archive_path.is_file():
        raise ValueError("Choose an existing Panel Guard AI backup file.")

    db_path = database_path().resolve()
    inspections_location = inspection_root()
    if inspections_location.is_symlink():
        raise ValueError("The current inspections folder is a symbolic link; restore was stopped.")
    inspections = inspections_location.resolve()
    if not _is_empty_existing_database(db_path):
        raise ValueError(
            "This computer already has saved inspections. Export a backup first; "
            "restore will not overwrite existing inspection data."
        )
    if inspections.exists() and any(inspections.iterdir()):
        raise ValueError(
            "The current inspections folder is not empty. Restore will not overwrite existing files."
        )

    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                raise ValueError("Backup contains too many files.")
            info_by_name: dict[str, zipfile.ZipInfo] = {}
            normalized_names: set[str] = set()
            total_archive_size = 0
            for info in infos:
                if info.is_dir():
                    raise ValueError("Backup contains unexpected directory entries.")
                if info.filename == MANIFEST_NAME:
                    name = MANIFEST_NAME
                else:
                    name = _relative_member_name(info.filename)
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ValueError("Backup contains a symbolic link.")
                if info.flag_bits & 0x1:
                    raise ValueError("Encrypted backup archives are not supported.")
                if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise ValueError("Backup uses an unsupported compression method.")
                if name.casefold() in normalized_names:
                    raise ValueError("Backup contains duplicate file names.")
                normalized_names.add(name.casefold())
                if name == MANIFEST_NAME:
                    continue
                if info.file_size > MAX_MEMBER_BYTES:
                    raise ValueError(f"Backup file is too large: {name}")
                total_archive_size += info.file_size
                if total_archive_size > MAX_TOTAL_UNCOMPRESSED_BYTES:
                    raise ValueError("Backup exceeds the expanded data size limit.")
                info_by_name[name] = info

            manifest_infos = [info for info in infos if info.filename == MANIFEST_NAME]
            if len(manifest_infos) != 1:
                raise ValueError("Backup must contain exactly one manifest.json.")
            if manifest_infos[0].file_size > MAX_MANIFEST_BYTES:
                raise ValueError("Backup manifest is too large.")
            raw_manifest = _read_archive_member_bounded(
                archive, manifest_infos[0], MAX_MANIFEST_BYTES
            )
            checked = _validate_manifest(raw_manifest, set(info_by_name))
            manifest = checked["manifest"]

            with tempfile.TemporaryDirectory(
                prefix=".panel-guard-restore-", dir=db_path.parent
            ) as temp_name:
                stage = Path(temp_name)
                _verify_and_stage(archive, info_by_name, checked["expected"], stage)
                staged_db = stage / "database" / "panel_guard.sqlite3"
                staged_inspections = stage / "inspections"
                if not staged_inspections.exists():
                    staged_inspections.mkdir()
                _rebase_database_paths(staged_db, staged_inspections, inspections)
                database_version = _validate_database(staged_db)
                try:
                    manifest_database_version = int(manifest.get("database_schema_version", -1))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Backup manifest contains an invalid database schema version.") from exc
                if manifest_database_version != database_version:
                    raise ValueError("Backup manifest database schema version does not match the database.")

                # Preserve the empty first-run profile until both new paths are in place.
                previous_db = stage / "previous-panel_guard.sqlite3"
                previous_inspections = stage / "previous-inspections"
                moved_old_db = moved_old_inspections = False
                moved_new_db = moved_new_inspections = False
                try:
                    if inspections.exists():
                        os.replace(inspections, previous_inspections)
                        moved_old_inspections = True
                    if db_path.exists():
                        os.replace(db_path, previous_db)
                        moved_old_db = True
                    os.replace(staged_inspections, inspections)
                    moved_new_inspections = True
                    os.replace(staged_db, db_path)
                    moved_new_db = True
                except Exception:
                    if moved_new_db and db_path.exists():
                        db_path.unlink()
                    if moved_new_inspections and inspections.exists():
                        shutil.rmtree(inspections)
                    if moved_old_db and previous_db.exists():
                        os.replace(previous_db, db_path)
                    if moved_old_inspections and previous_inspections.exists():
                        os.replace(previous_inspections, inspections)
                    raise

            return {
                "restored_file_count": len(checked["expected"]),
                "restored_data_size_bytes": checked["total_size"],
                "database_schema_version": database_version,
                "backup_created_at_utc": str(manifest.get("created_at_utc") or ""),
            }
    except zipfile.BadZipFile as exc:
        raise ValueError("The selected file is not a valid ZIP backup.") from exc
