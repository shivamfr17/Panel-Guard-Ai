import io
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.train_public_wiring_faults import (
    download_archive,
    extract_archive,
    ordered_names,
    parse_label_text,
    per_class_ap50,
)


class PublicWiringFaultPilotTests(unittest.TestCase):
    def test_orders_numeric_class_mapping(self):
        self.assertEqual(ordered_names({"1": "plug", "0": "wire"}), ["wire", "plug"])

    def test_rejects_noncontinuous_class_ids(self):
        with self.assertRaisesRegex(ValueError, "continuous"):
            ordered_names({0: "wire", 2: "plug"})

    def test_accepts_valid_normalized_yolo_boxes(self):
        self.assertEqual(parse_label_text("1 0.5 0.5 0.2 0.4\n", 2, Path("label.txt")), [1])

    def test_rejects_out_of_range_class_ids_and_boxes(self):
        with self.assertRaisesRegex(ValueError, "Class ID"):
            parse_label_text("2 0.5 0.5 0.2 0.4\n", 2, Path("label.txt"))
        with self.assertRaisesRegex(ValueError, "bounds"):
            parse_label_text("0 0.1 0.5 0.4 0.2\n", 2, Path("label.txt"))

    def test_maps_per_class_metrics_to_source_class_order(self):
        metrics = SimpleNamespace(
            box=SimpleNamespace(ap50=[0.6, 0.8], ap_class_index=[1, 0])
        )
        self.assertEqual(per_class_ap50(metrics, ["wire", "plug"]), {"plug": 0.6, "wire": 0.8})

    def test_rejects_archive_path_traversal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive_path = root / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../escaped.txt", "not allowed")

            with self.assertRaisesRegex(ValueError, "Unsafe path"):
                extract_archive(archive_path, root / "extracted")
            self.assertFalse((root / "escaped.txt").exists())

    def test_rejects_archive_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive_path = root / "symlink.zip"
            link = zipfile.ZipInfo("dataset/link")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr(link, "../outside")

            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                extract_archive(archive_path, root / "extracted")

    def test_reports_download_denial_body_and_removes_partial_archive(self):
        error = HTTPError(
            "https://example.test/dataset.zip",
            403,
            "Forbidden",
            {},
            io.BytesIO(b"<Error><Code>AccessDenied</Code></Error>"),
        )
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "source.zip"
            with patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaisesRegex(RuntimeError, "AccessDenied"):
                    download_archive(archive_path)
            self.assertFalse(archive_path.exists())
            self.assertFalse(archive_path.with_suffix(".zip.part").exists())


if __name__ == "__main__":
    unittest.main()
