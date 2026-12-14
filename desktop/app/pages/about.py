from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from desktop.app.widgets import PageHeader, SectionCard, page_margins


class AboutPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        page_margins(layout)
        layout.addWidget(PageHeader(
            "About Panel Guard AI",
            "A local-first visual inspection assistant for electrical control-panel photographs.",
        ))

        overview = SectionCard(
            "What the application does",
            "Panel Guard AI helps organise panel photographs and review visible information. It is designed to keep your inspection data on your computer.",
        )
        overview.body.addWidget(QLabel(
            "• Import and preserve original cabinet photographs.\n"
            "• Read visible labels using local Tesseract OCR.\n"
            "• Compare OCR text with a CSV or Excel reference list.\n"
            "• Review optional component-region suggestions from a local vision model.\n"
            "• Keep inspection folders and records on this computer."
        ))
        layout.addWidget(overview)

        grid = QGridLayout()
        cards = [
            ("Offline-first", "Core workflows are local. No account or cloud inference is required."),
            ("Human review", "OCR text and model suggestions are candidates. Verify important results on the photo."),
            ("Originals preserved", "Analysis outputs are saved separately; imported originals are not overwritten."),
            ("Optional AI", "GPU acceleration and specialist models are optional. CPU mode remains the baseline."),
        ]
        for index, (title, description) in enumerate(cards):
            card = SectionCard(title, description)
            grid.addWidget(card, index // 2, index % 2)
        layout.addLayout(grid)

        safety = SectionCard("Important safety boundary")
        safety_note = QLabel(
            "A photograph cannot prove electrical continuity, terminal tightness, live/dead state or safe wiring. "
            "An OCR mismatch or a missing model suggestion is not proof that a component or wire is missing. "
            "This software is not electrical safety certification. A qualified person must inspect and confirm findings."
        )
        safety_note.setObjectName("hintBox")
        safety_note.setWordWrap(True)
        safety.body.addWidget(safety_note)
        layout.addWidget(safety)
        layout.addStretch(1)
