from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from desktop.services.image_store import inspection_root


def database_path() -> Path:
    path = inspection_root().parent / "panel_guard.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database() -> None:
    """Create the local schema. Safe to call each time the application starts."""
    with _connect() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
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


def create_inspection(inspection_id: str, folder_path: str, title: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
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

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect() as connection:
        cursor = connection.execute(
            "UPDATE inspections SET title = ?, updated_at = ? WHERE id = ?",
            (cleaned_title, now, inspection_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("The selected inspection no longer exists.")


def add_inspection_photo(inspection_id: str, original_path: str) -> None:
    path = Path(original_path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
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
