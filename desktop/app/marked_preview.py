"""Inspect a full-resolution copy without changing the inspection photograph."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QScrollArea, QSlider, QVBoxLayout,
)

LEGENDS = {
    "components": (
        "<b style='color:#036496'>■ Components</b> &nbsp; "
        "<b style='color:#007667'>■ Wires</b> &nbsp; "
        "<b style='color:#c6202b'>■ Possible damage</b>"
    ),
    "comparison": (
        "<b style='color:#15803d'>■ Matched</b> &nbsp; "
        "<b style='color:#b91c1c'>■ Not in reference</b> &nbsp; "
        "<b style='color:#ac6300'>■ Check reading</b> &nbsp; "
        "<b style='color:#7b35b6'>■ Expected location</b>"
    ),
    "ocr": "Recognized text regions",
    "original": "Original photograph",
}


def comparison_note(report):
    missing = [row for row in report.get("results", [])
               if row.get("status") == "NOT_FOUND_IN_OCR_REVIEW"]
    positions = [str(row.get("expected_label", "")) for row in report.get("results", [])
                 if row.get("status") == "POSITION_REVIEW"]
    position_note = "Check position and framing for " + ", ".join(positions[:6]) if positions else ""
    if len(positions) > 6:
        position_note += f" and {len(positions) - 6} more"
    if not missing:
        return position_note or "Check readings against the original photograph."
    unknown = [str(row["expected_label"]) for row in missing if not row.get("expected_region_pct")]
    note = f"{len(missing)} unread reference label(s). This does not confirm a missing wire."
    if unknown:
        note += " No location supplied for " + ", ".join(unknown[:6])
        if len(unknown) > 6:
            note += f" and {len(unknown) - 6} more"
    return (note + " · " + position_note) if position_note else note


class MarkedPreview(QDialog):
    def __init__(self, parent, paths, initial, notes):
        super().__init__(parent)
        self.paths = paths
        self.notes = notes
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Inspection photo")
        self.resize(1000, 700)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        header = QHBoxLayout()
        self.choice = QComboBox()
        self.choice.setAccessibleName("Photo view")
        for key, title in (("components", "Components and wires"), ("comparison", "Reference check"),
                           ("ocr", "Scanned labels"), ("original", "Original photo")):
            if key in paths:
                self.choice.addItem(title, key)
        self.choice.setCurrentIndex(self.choice.findData(initial))
        header.addWidget(self.choice)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        header.addWidget(self.legend, 1)
        layout.addLayout(header)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setStyleSheet("QScrollArea {background:#102b39; border:0;}")
        self.photo = QLabel()
        self.scroll.setWidget(self.photo)
        layout.addWidget(self.scroll, 1)
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        controls = QHBoxLayout()
        fit = QPushButton("Fit")
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setAccessibleName("Zoom from fit")
        self.zoom.setRange(100, 500)
        self.value = QLabel()
        self.save = QPushButton("Save marked PNG")
        self.save.setObjectName("primary")
        close = QPushButton("Close")
        for control in (fit, self.zoom, self.value, self.save, close):
            controls.addWidget(control)
        layout.addLayout(controls)
        close.clicked.connect(self.close)
        self.save.clicked.connect(self.export)
        fit.clicked.connect(lambda: self.zoom.setValue(100))
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.zoom.valueChanged.connect(lambda: self.timer.start(20))
        self.choice.currentIndexChanged.connect(self.load_view)
        self.load_view()

    def load_view(self):
        key = self.choice.currentData()
        self.legend.setText(LEGENDS[key])
        self.note.setText(self.notes.get(key, ""))
        reader = QImageReader(str(self.paths[key]))
        reader.setAutoTransform(True)
        self.image = reader.read()
        self.save.setEnabled(key != "original" and not self.image.isNull())
        self.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.timer.start(30)

    def render(self):
        if self.image.isNull():
            self.photo.setText("Photo unavailable")
            self.photo.adjustSize()
            return
        zoom = self.zoom.value()
        self.value.setText(f"{zoom}%")
        bounds = self.scroll.viewport().size()
        size = self.image.size().scaled(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        # Cap the display buffer. Export always uses the untouched full-size PNG.
        target = (size * (zoom / 100)).boundedTo(QSize(8192, 8192))
        pix = QPixmap.fromImage(self.image.scaled(target, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
        self.photo.setFixedSize(pix.size())
        self.photo.setPixmap(pix)

    def export(self):
        current = self.paths[self.choice.currentData()]
        name, _ = QFileDialog.getSaveFileName(self, "Save marked image", current.name, "PNG (*.png)")
        if not name:
            return
        dest = Path(name)
        if dest.suffix.lower() != ".png":
            dest = Path(name + ".png")
        try:
            if any(dest.resolve() == path.resolve() or (dest.exists() and dest.samefile(path))
                   for path in self.paths.values()):
                raise ValueError("Choose a different filename to preserve the inspection files.")
            if not self.image.save(str(dest), "PNG"):
                raise OSError("Could not save the image. Check the folder and free space.")
            self.note.setText(f"Saved {dest}")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
