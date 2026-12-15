from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from desktop.services.reference_compare import load_reference_labels

MAX_REFERENCE_BYTES = 20 * 1024 * 1024
MANIFEST_NAME = "reference_document.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_reference_document(source: str | Path, workspace_folder: str | Path) -> tuple[Path, dict]:
    """Validate and preserve a portable, integrity-checked copy in an inspection."""
    source_path = Path(source).expanduser()
    if not source_path.is_file():
        raise ValueError("The selected reference file does not exist.")
    if source_path.suffix.lower() not in {".csv", ".xlsx"}:
        raise ValueError("Use a CSV or XLSX reference file.")
    size = source_path.stat().st_size
    if size <= 0:
        raise ValueError("The selected reference file is empty.")
    if size > MAX_REFERENCE_BYTES:
        raise ValueError("Reference files must be 20 MB or smaller.")

    labels = load_reference_labels(source_path)
    digest = _sha256(source_path)
    folder = Path(workspace_folder)
    references_dir = folder / "references"
    references_dir.mkdir(parents=True, exist_ok=True)

    original_name = source_path.name
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", original_name).strip("._")
    if not safe_name:
        safe_name = "reference" + source_path.suffix.lower()
    destination = references_dir / safe_name
    if destination.exists() and _sha256(destination) != digest:
        destination = references_dir / f"{destination.stem}_{digest[:10]}{destination.suffix}"
    if not destination.exists():
        temporary_copy = destination.with_suffix(destination.suffix + ".tmp")
        try:
            shutil.copyfile(source_path, temporary_copy)
            temporary_copy.replace(destination)
        finally:
            temporary_copy.unlink(missing_ok=True)

    metadata = {
        "schema_version": 1,
        "original_filename": original_name,
        "stored_filename": destination.name,
        "format": source_path.suffix.lower().lstrip("."),
        "sha256": digest,
        "size_bytes": size,
        "label_count": len(labels),
        "imported_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    manifest_path = references_dir / MANIFEST_NAME
    temporary = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(manifest_path)
    return destination, metadata


def load_reference_document(workspace_folder: str | Path) -> tuple[Path, dict] | None:
    """Load the saved reference and reject missing, unsafe or modified copies."""
    manifest_path = Path(workspace_folder) / "references" / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        metadata = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Saved reference metadata could not be read: {exc}") from exc
    if not isinstance(metadata, dict) or metadata.get("schema_version") != 1:
        raise ValueError("Saved reference metadata has an unsupported format.")
    stored_name = str(metadata.get("stored_filename") or "")
    if not stored_name or Path(stored_name).name != stored_name:
        raise ValueError("Saved reference metadata contains an invalid filename.")
    reference_path = manifest_path.parent / stored_name
    if not reference_path.is_file():
        raise ValueError("The saved reference document is missing from this inspection.")
    actual_digest = _sha256(reference_path)
    expected_digest = str(metadata.get("sha256") or "").lower()
    if len(expected_digest) != 64 or actual_digest != expected_digest:
        raise ValueError("The saved reference document has changed. Re-import the approved file.")
    try:
        expected_label_count = int(metadata.get("label_count", -1))
    except (TypeError, ValueError) as exc:
        raise ValueError("Saved reference metadata contains an invalid label count.") from exc
    if expected_label_count < 1:
        raise ValueError("Saved reference metadata contains an invalid label count.")
    # Re-validate its structure as well as its bytes before it is used for matching.
    labels = load_reference_labels(reference_path)
    if len(labels) != expected_label_count:
        raise ValueError("The saved reference label count no longer matches its manifest.")
    return reference_path, metadata
