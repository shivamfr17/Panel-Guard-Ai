from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from desktop.services.image_store import inspection_root


CURRENT_SCHEMA_VERSION = 3
QC_REVIEW_STATUSES = {"OPEN", "REVIEWED"}


def database_path() -> Path:
    path = inspection_root().parent / "panel_guard.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_schema_version() -> int:
    with _connect() as connection:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])


def initialize_database() -> None:
    """Create the base schema and apply safe, ordered local database migrations."""
    with _connect() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version > CURRENT_SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current_version} is newer than this app "
                f"supports (maximum {CURRENT_SCHEMA_VERSION}). Update Panel Guard AI."
            )

        # Version 1 is the original released inspection/photo schema. This is also
        # safe for existing databases created before PRAGMA user_version was used.
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS inspections (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                folder_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS inspection_photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inspection_id TEXT NOT NULL,
                original_path TEXT NOT NULL UNIQUE,
                filename TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                FOREIGN KEY (inspection_id) REFERENCES inspections(id)
                    ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_inspections_created
                ON inspections(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_photos_inspection
                ON inspection_photos(inspection_id);
            """
        )
        if current_version < 1:
            connection.execute("PRAGMA user_version = 1")
            current_version = 1

        # Version 2 adds an auditable, per-finding QC review decision store.
        # Keep the migration in one transaction so an interrupted upgrade can retry.
        if current_version < 2:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS qc_finding_reviews (
                        inspection_id TEXT NOT NULL,
                        photo_filename TEXT NOT NULL,
                        finding_id TEXT NOT NULL,
                        finding_fingerprint TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('OPEN', 'REVIEWED')),
                        reviewer TEXT NOT NULL DEFAULT '',
                        note TEXT NOT NULL DEFAULT '',
                        reviewed_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (inspection_id, photo_filename, finding_id),
                        FOREIGN KEY (inspection_id) REFERENCES inspections(id)
                            ON DELETE CASCADE
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_qc_finding_reviews_inspection
                    ON qc_finding_reviews(inspection_id, photo_filename, status)
                    """
                )
                connection.execute("PRAGMA user_version = 2")
                connection.commit()
            except Exception:
                connection.rollback()
                raise

        # Version 3 stores independent human decisions for individual VLM observations.
        if current_version < 3:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS vision_observation_reviews (
                        inspection_id TEXT NOT NULL,
                        photo_filename TEXT NOT NULL,
                        observation_id TEXT NOT NULL,
                        observation_fingerprint TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('OPEN', 'CONFIRMED', 'DISMISSED')),
                        reviewer TEXT NOT NULL DEFAULT '',
                        note TEXT NOT NULL DEFAULT '',
                        reviewed_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (inspection_id, photo_filename, observation_id),
                        FOREIGN KEY (inspection_id) REFERENCES inspections(id)
                            ON DELETE CASCADE
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_vision_observation_reviews_inspection
                    ON vision_observation_reviews(inspection_id, photo_filename, status)
                    """
                )
                connection.execute("PRAGMA user_version = 3")
                connection.commit()
            except Exception:
                connection.rollback()
                raise


def create_inspection(inspection_id: str, folder_path: str, title: str | None = None) -> None:
    now = _utc_now()
    with _connect() as connection:
        connection.execute(
            """INSERT INTO inspections
               (id, title, folder_path, status, created_at, updated_at)
               VALUES (?, ?, ?, 'IN_PROGRESS', ?, ?)""",
            (inspection_id, title or inspection_id, str(folder_path), now, now),
        )


def update_inspection_title(inspection_id: str, title: str) -> None:
    """Update a saved workspace name without changing its folder or photo records."""
    cleaned_title = str(title).strip()
    if not cleaned_title:
        raise ValueError("Inspection name cannot be empty.")
    if len(cleaned_title) > 120:
        raise ValueError("Inspection name must be 120 characters or fewer.")

    now = _utc_now()
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE inspections SET title = ?, updated_at = ? WHERE id = ?",
            (cleaned_title, now, inspection_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("The selected inspection no longer exists.")


def add_inspection_photo(inspection_id: str, original_path: str) -> None:
    path = Path(original_path)
    now = _utc_now()
    with _connect() as connection:
        connection.execute(
            """INSERT OR IGNORE INTO inspection_photos
               (inspection_id, original_path, filename, imported_at)
               VALUES (?, ?, ?, ?)""",
            (inspection_id, str(path), path.name, now),
        )
        connection.execute(
            "UPDATE inspections SET updated_at = ? WHERE id = ?",
            (now, inspection_id),
        )


def list_inspections(limit: int = 100) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 500))
    with _connect() as connection:
        rows = connection.execute(
            """SELECT i.id, i.title, i.folder_path, i.status, i.created_at,
                      i.updated_at, COUNT(p.id) AS photo_count
               FROM inspections AS i
               LEFT JOIN inspection_photos AS p ON p.inspection_id = i.id
               GROUP BY i.id
               ORDER BY i.created_at DESC
               LIMIT ?""",
            (safe_limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_inspection_photos(inspection_id: str) -> list[dict[str, Any]]:
    """Return imported photo metadata for one saved inspection workspace."""
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, original_path, filename, imported_at
               FROM inspection_photos
               WHERE inspection_id = ?
               ORDER BY imported_at ASC, id ASC""",
            (inspection_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_qc_finding_review(
    inspection_id: str,
    photo_filename: str,
    finding_id: str,
    finding_fingerprint: str,
    *,
    status: str = "REVIEWED",
    reviewer: str = "",
    note: str = "",
) -> dict[str, Any]:
    """Upsert an auditable review decision for one deterministic QC finding."""
    clean_photo = Path(str(photo_filename).replace("\\", "/")).name.strip()
    clean_finding = str(finding_id).strip()
    fingerprint = str(finding_fingerprint).strip().lower()
    clean_status = str(status).strip().upper()
    clean_reviewer = str(reviewer).strip()
    clean_note = str(note).strip()

    if not clean_photo or len(clean_photo) > 255:
        raise ValueError("A valid photograph filename is required.")
    if not clean_finding or len(clean_finding) > 100:
        raise ValueError("A valid QC finding ID is required.")
    if len(fingerprint) != 64 or any(char not in "0123456789abcdef" for char in fingerprint):
        raise ValueError("Finding fingerprint must be a SHA-256 hex digest.")
    if clean_status not in QC_REVIEW_STATUSES:
        raise ValueError("QC review status must be OPEN or REVIEWED.")
    if len(clean_reviewer) > 100:
        raise ValueError("Reviewer name must be 100 characters or fewer.")
    if len(clean_note) > 2000:
        raise ValueError("Review note must be 2,000 characters or fewer.")

    now = _utc_now()
    reviewed_at = now if clean_status == "REVIEWED" else None
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO qc_finding_reviews (
                inspection_id, photo_filename, finding_id, finding_fingerprint,
                status, reviewer, note, reviewed_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (inspection_id, photo_filename, finding_id) DO UPDATE SET
                finding_fingerprint = excluded.finding_fingerprint,
                status = excluded.status,
                reviewer = excluded.reviewer,
                note = excluded.note,
                reviewed_at = excluded.reviewed_at,
                updated_at = excluded.updated_at
            """,
            (
                inspection_id, clean_photo, clean_finding, fingerprint,
                clean_status, clean_reviewer, clean_note, reviewed_at, now, now,
            ),
        )
        row = connection.execute(
            """
            SELECT inspection_id, photo_filename, finding_id, finding_fingerprint,
                   status, reviewer, note, reviewed_at, created_at, updated_at
            FROM qc_finding_reviews
            WHERE inspection_id = ? AND photo_filename = ? AND finding_id = ?
            """,
            (inspection_id, clean_photo, clean_finding),
        ).fetchone()
    return dict(row)


def list_qc_finding_reviews(
    inspection_id: str,
    photo_filename: str | None = None,
) -> list[dict[str, Any]]:
    """Read saved review decisions, optionally limited to one source photograph."""
    with _connect() as connection:
        if photo_filename is None:
            rows = connection.execute(
                """
                SELECT inspection_id, photo_filename, finding_id, finding_fingerprint,
                       status, reviewer, note, reviewed_at, created_at, updated_at
                FROM qc_finding_reviews
                WHERE inspection_id = ?
                ORDER BY photo_filename, finding_id
                """,
                (inspection_id,),
            ).fetchall()
        else:
            clean_photo = Path(str(photo_filename).replace("\\", "/")).name
            rows = connection.execute(
                """
                SELECT inspection_id, photo_filename, finding_id, finding_fingerprint,
                       status, reviewer, note, reviewed_at, created_at, updated_at
                FROM qc_finding_reviews
                WHERE inspection_id = ? AND photo_filename = ?
                ORDER BY finding_id
                """,
                (inspection_id, clean_photo),
            ).fetchall()
    return [dict(row) for row in rows]


VISION_REVIEW_STATUSES = {"OPEN", "CONFIRMED", "DISMISSED"}


def save_vision_observation_review(
    inspection_id: str,
    photo_filename: str,
    observation_id: str,
    observation_fingerprint: str,
    *,
    status: str = "CONFIRMED",
    reviewer: str = "",
    note: str = "",
) -> dict[str, Any]:
    """Upsert an auditable human decision for one fingerprinted VLM observation."""
    clean_photo = Path(str(photo_filename).replace("\\", "/")).name.strip()
    clean_observation = str(observation_id).strip()
    fingerprint = str(observation_fingerprint).strip().lower()
    clean_status = str(status).strip().upper()
    clean_reviewer = str(reviewer).strip()
    clean_note = str(note).strip()

    if not clean_photo or len(clean_photo) > 255:
        raise ValueError("A valid photograph filename is required.")
    if not clean_observation or len(clean_observation) > 100:
        raise ValueError("A valid visual observation ID is required.")
    if len(fingerprint) != 64 or any(char not in "0123456789abcdef" for char in fingerprint):
        raise ValueError("Observation fingerprint must be a SHA-256 hex digest.")
    if clean_status not in VISION_REVIEW_STATUSES:
        raise ValueError("Visual review status must be OPEN, CONFIRMED or DISMISSED.")
    if len(clean_reviewer) > 100:
        raise ValueError("Reviewer name must be 100 characters or fewer.")
    if len(clean_note) > 2000:
        raise ValueError("Review note must be 2,000 characters or fewer.")

    now = _utc_now()
    reviewed_at = now if clean_status != "OPEN" else None
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO vision_observation_reviews (
                inspection_id, photo_filename, observation_id, observation_fingerprint,
                status, reviewer, note, reviewed_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (inspection_id, photo_filename, observation_id) DO UPDATE SET
                observation_fingerprint = excluded.observation_fingerprint,
                status = excluded.status,
                reviewer = excluded.reviewer,
                note = excluded.note,
                reviewed_at = excluded.reviewed_at,
                updated_at = excluded.updated_at
            """,
            (
                inspection_id, clean_photo, clean_observation, fingerprint,
                clean_status, clean_reviewer, clean_note, reviewed_at, now, now,
            ),
        )
        row = connection.execute(
            """
            SELECT inspection_id, photo_filename, observation_id, observation_fingerprint,
                   status, reviewer, note, reviewed_at, created_at, updated_at
            FROM vision_observation_reviews
            WHERE inspection_id = ? AND photo_filename = ? AND observation_id = ?
            """,
            (inspection_id, clean_photo, clean_observation),
        ).fetchone()
    return dict(row)


def list_vision_observation_reviews(
    inspection_id: str,
    photo_filename: str | None = None,
) -> list[dict[str, Any]]:
    """Read saved VLM observation decisions, optionally limited to one photo."""
    with _connect() as connection:
        if photo_filename is None:
            rows = connection.execute(
                """
                SELECT inspection_id, photo_filename, observation_id, observation_fingerprint,
                       status, reviewer, note, reviewed_at, created_at, updated_at
                FROM vision_observation_reviews
                WHERE inspection_id = ?
                ORDER BY photo_filename, observation_id
                """,
                (inspection_id,),
            ).fetchall()
        else:
            clean_photo = Path(str(photo_filename).replace("\\", "/")).name
            rows = connection.execute(
                """
                SELECT inspection_id, photo_filename, observation_id, observation_fingerprint,
                       status, reviewer, note, reviewed_at, created_at, updated_at
                FROM vision_observation_reviews
                WHERE inspection_id = ? AND photo_filename = ?
                ORDER BY observation_id
                """,
                (inspection_id, clean_photo),
            ).fetchall()
    return [dict(row) for row in rows]
