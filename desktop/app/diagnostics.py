from __future__ import annotations

import json
import os
import platform
import tempfile
from pathlib import Path
from typing import Any

from desktop.services.image_store import inspection_root
from desktop.services.sqlite_store import get_schema_version, initialize_database


def run_startup_self_check() -> dict[str, Any]:
    """Check packaged-app essentials without opening the interactive desktop window."""
    checks: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    try:
        root = inspection_root()
        record("user_data_directory", root.is_dir(), str(root))
    except Exception as exc:
        root = None
        record("user_data_directory", False, f"{type(exc).__name__}: {exc}")

    if root is not None:
        try:
            with tempfile.NamedTemporaryFile(prefix=".panel_guard_write_test_", dir=root, delete=True):
                pass
            record("user_data_writable", True, "Application data directory is writable.")
        except Exception as exc:
            record("user_data_writable", False, f"{type(exc).__name__}: {exc}")

    try:
        initialize_database()
        version = get_schema_version()
        record("sqlite_database", version == 3, f"Database initialized; schema version {version}.")
    except Exception as exc:
        record("sqlite_database", False, f"{type(exc).__name__}: {exc}")

    try:
        from PySide6.QtCore import qVersion
        record("qt_runtime", True, f"Qt {qVersion()} loaded.")
    except Exception as exc:
        record("qt_runtime", False, f"{type(exc).__name__}: {exc}")

    try:
        from desktop.services.ocr_service import configure_tesseract
        engine = configure_tesseract()
        record("tesseract_ocr", True, f"Tesseract {engine['version']} ({engine['path']}).")
    except Exception as exc:
        # OCR is an optional capability. A missing OCR engine must not prevent
        # the user from opening the desktop app or using its non-OCR workflows.
        record("tesseract_ocr", False, f"Optional OCR unavailable: {type(exc).__name__}: {exc}")

    required = {"user_data_directory", "user_data_writable", "sqlite_database", "qt_runtime"}
    blocking_failures = [
        item for item in checks
        if item["name"] in required and not item["ok"]
    ]
    return {
        "application": "Panel Guard AI",
        "self_check_version": 1,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "frozen": bool(getattr(__import__("sys"), "frozen", False)),
        "ok": not blocking_failures,
        "checks": checks,
        "notes": [
            "Tesseract is optional; its absence disables OCR only.",
            "Optional AI model weights are not downloaded or validated by this check.",
            "A successful startup check does not validate detection accuracy or electrical safety.",
        ],
    }


def main() -> int:
    result = run_startup_self_check()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
