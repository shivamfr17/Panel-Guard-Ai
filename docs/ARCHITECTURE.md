# Panel Guard AI — Architecture

## Product boundary

Panel Guard AI is a Windows-first desktop inspection aid. Normal inspection must work without internet. Online links are optional conveniences and must not be dependencies of inspection.

## Desktop application

- UI: PySide6.
- Local orchestration: Python services.
- Image processing: OpenCV.
- Object detection: YOLO-family model selected and benchmarked for the target dataset.
- OCR: evaluate Tesseract and PaddleOCR against labelled panel photographs; do not assume one engine wins without measurement.
- Second visual review: local vision-language model served by Ollama. Qwen3-VL 2B is the initial candidate and must be benchmarked on actual hardware and images.
- Local persistence: SQLite plus local image/evidence directories.
- Reports: PDF generated locally.

## Two-layer inspection

1. Layer 1 runs specialized local detectors, OCR and deterministic reference checks. It stores evidence, coordinates, model versions and confidence values.
2. Layer 2 independently reviews the original image and selected crops alongside Layer 1 findings. It can agree, dispute, add a suspected observation or mark uncertainty.
3. Reconciliation preserves both layer outputs. Disagreements and low-confidence findings go to human review.

The VLM is not treated as ground truth and must not certify electrical safety.

## Mobile scanner

Planned companion: Flutter Android application. The desktop starts a temporary local receiver and displays a short-lived QR pairing payload. The phone joins the same local network, pairs using a one-time token, and uploads images to the desktop. Receiver is bound to the local interface, validates file type and size, stores uploads in a quarantine/inbox folder, and returns transfer status. No public internet exposure and no automatic cloud uploads.

Fallbacks: USB/manual import and local hotspot.

## Optional online features

Website, GitHub and Open Collective links open externally. They are not used for inference, storage or account requirements. No inspection image or drawing is uploaded automatically.

## Data and safety

- Preserve original images; process copies.
- Record provenance, model/version, timestamps and evidence coordinates.
- Use PASS, FAIL and REVIEW statuses with explicit reasons.
- Missing OCR alone is not proof of a missing wire.
- OCR confidence is not a probability of correctness.
- A photograph cannot establish continuity, terminal connectivity or electrical safety.
- Human/qualified technician review remains required.
