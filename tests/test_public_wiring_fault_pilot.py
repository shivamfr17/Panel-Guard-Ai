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
    SPLITS,
    _find_layout,
    _read_class_names,
    audit_dataset,
    download_archive,
    extract_archive,
    ordered_names,
    parse_label_text,
    per_class_ap50,
)


class PublicWiringFaultPilotTests(unittest.TestCase):
    def test_prefers_dataset_yaml_over_other_class_orders(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "wiring"
            folder.mkdir()
            (root / "another.yaml").write_text("names: [fault, good]")
            (folder / "data.yaml").write_text("nc: 2\nnames: [good, fault]")
            self.assertEqual(_read_class_names(folder, root), ["good", "fault"])
            (folder / "second.yml").write_text("names: [fault, good]")
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                _read_class_names(folder, root)

    def test_wrapper_yaml_allowed_but_sibling_experiment_is_never_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "sample" / "wiring"
            folder.mkdir(parents=True)
            other = root / "unrelated"
            other.mkdir()
            (other / "data.yaml").write_text("names: [incorrect]")
            with self.assertRaises(FileNotFoundError):
                _read_class_names(folder, root)
            (root / "data.yml").write_text("names: [wire]")
            self.assertEqual(_read_class_names(folder, root), ["wire"])

    def test_rejects_multiple_dataset_layouts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("a", "b"):
                for sub in ("images", "labels"):
                    for split in SPLITS.values():
                        (root / name / sub / split).mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "Multiple wiring datasets"):
                _find_layout(root)

    def test_audit_excludes_unpaired_and_unchecked_training_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dataset = root / "sample"
            from PIL import Image

            for index, split in enumerate(SPLITS.values()):
                for sub in ("images", "labels"):
                    (dataset / sub / split).mkdir(parents=True)
                Image.new("RGB", (24, 24), (index * 70, 20, 30)).save(
                    dataset / "images" / split / "example.png"
                )
                (dataset / "labels" / split / "example.txt").write_text("0 0.5 0.5 0.2 0.3")
            (dataset / "data.yml").write_text("names: [wire]")
            output = root / "prepared"
            self.assertEqual(audit_dataset(dataset, output)["unique_image_hashes"], 3)
            for sub, filename, message in [
                ("images", "example.jpg", "share an annotation"),
                ("labels", "orphan.txt", "Unpaired annotation"),
                ("images", "extra.webp", "Unexpected file"),
            ]:
                extra = dataset / sub / SPLITS["train"] / filename
                extra.touch()
                with self.assertRaisesRegex(ValueError, message):
                    audit_dataset(dataset, output)
                extra.unlink()
            (dataset / "images" / SPLITS["train"] / "nested").mkdir()
            with self.assertRaisesRegex(ValueError, "subdirectory"):
                audit_dataset(dataset, output)

    def test_duplicate_pixels_are_rejected_even_if_image_encoding_differs(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "names.yml").write_text("names: [wire]")
            for index, split in enumerate(SPLITS.values()):
                for sub in ("images", "labels"):
                    (root / sub / split).mkdir(parents=True)
                name = "wire.bmp" if index else "wire.png"
                Image.new("RGB", (18, 18), "gray").save(root / "images" / split / name)
                (root / "labels" / split / "wire.txt").write_text("0 0.5 0.5 0.1 0.1")
            with self.assertRaisesRegex(ValueError, "Repeated decoded photo"):
                audit_dataset(root, root / "output")

    def test_does_not_convert_missing_class_names_into_strings(self):
        with self.assertRaisesRegex(ValueError, "strings"):
            ordered_names(["wire", None])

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
